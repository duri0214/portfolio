import asyncio
import json
import logging
import re
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from django import forms
from django.core.exceptions import PermissionDenied
from django.core import signing
from django.http import Http404, JsonResponse, StreamingHttpResponse
from django.shortcuts import render
from django.views import View

from ai_agent.domain.dataprovider.corporate_search import (
    CorporateSearch,
    CorporateSearchError,
)
from ai_agent.domain.repository.observations import ObservationRepository
from ai_agent.domain.service.due_diligence import DueDiligenceService
from ai_agent.domain.service.investigation_retry import InvestigationRetry
from ai_agent.domain.valueobject.investigation_finding import InvestigationFinding

logger = logging.getLogger(__name__)


class DueDiligenceForm(forms.Form):
    candidate = forms.CharField(widget=forms.HiddenInput())
    topics = forms.MultipleChoiceField(
        label="確認したいこと",
        choices=(
            ("法人情報", "法人情報・法人番号"),
            ("行政処分", "行政処分の情報"),
            ("事業内容", "事業内容・会社概要"),
            ("報道", "報道・企業発表"),
            ("口コミ・評判", "口コミ・評判"),
        ),
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        help_text="気になる項目を複数選べます。調査結果と出典の照合は人が行います。",
    )
    purpose = forms.CharField(
        label="詳しく確認したいこと（任意）",
        max_length=50,
        required=False,
        strip=True,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "例：リフォームの施工に関する評判",
            }
        ),
        help_text="業種やサービスなど、特に気になることがあれば入力してください。",
    )

    def clean(self):
        cleaned = super().clean()
        try:
            candidate = signing.loads(
                cleaned.get("candidate", ""),
                salt="due-diligence-candidate",
                max_age=3600,
            )
            if not all(
                candidate.get(key)
                for key in ("company", "location", "corporate_number")
            ):
                raise ValueError
            cleaned.update(candidate)
        except (signing.BadSignature, ValueError, TypeError, AttributeError):
            self.add_error("candidate", "法人を検索して選択してください。")
        topics = cleaned.get("topics", [])
        detail = cleaned.get("purpose", "")
        if not topics and not detail:
            self.add_error(
                "topics",
                "確認したい項目を選ぶか、詳しく確認したいことを入力してください。",
            )
        return cleaned


class CorporateSearchView(View):
    def get(self, request):
        if not request.user.is_superuser:
            raise PermissionDenied
        name = request.GET.get("name", "").strip()
        if not name or len(name) > 100:
            return JsonResponse(
                {"error": "企業名を100文字以内で入力してください。"}, status=400
            )
        try:
            candidates, divided = CorporateSearch.search(name)
        except CorporateSearchError as error:
            return JsonResponse({"error": str(error)}, status=502)
        for candidate in candidates:
            candidate["token"] = signing.dumps(
                candidate, salt="due-diligence-candidate"
            )
        return JsonResponse({"candidates": candidates, "divided": divided})


class DueDiligenceView(View):
    @staticmethod
    def _display_summary(item, topic):
        summary = dict(item)
        if topic == "法人実在性":
            parts = urlsplit(summary.get("corporate_url") or "")
            number = summary.get("corporate_number")
            summary["is_gbiz_source"] = bool(
                number
                and parts.scheme == "https"
                and parts.hostname == "info.gbiz.go.jp"
                and parse_qs(parts.query).get("hojinBango") == [number]
            )
            if summary["is_gbiz_source"] and re.fullmatch(r"[0-9]{13}", number):
                summary["tdb_url"] = (
                    "https://www.tdb.co.jp/service/u/1005.jsp?companyNumber=" + number
                )
            return summary
        summary["corporate_number"] = ""
        fields = {
            "行政処分": ("sanction_summary",),
            "企業公式情報": ("conclusion",),
            "報道・評判": ("news_summary", "reputation_summary"),
        }.get(topic, ())
        for field in fields:
            value = summary.get(field, "")
            if not isinstance(value, str):
                summary[field] = ""
                continue
            sentences = re.findall(r"[^。！？!?]+[。！？!?]?", value)
            summary[field] = "".join(
                sentence
                for sentence in sentences
                if not re.search(r"法人番号|[0-9０-９]{13}", sentence)
                and not re.search(r"所在地.*(?:一致|照合)", sentence)
                and not (
                    topic == "企業公式情報"
                    and re.search(r"行政処分|措置命令|業務停止命令", sentence)
                )
            ).strip()
        if fields and not any(summary.get(field) for field in fields):
            summary["status"] = "insufficient"
            if topic == "企業公式情報":
                summary["conclusion"] = "事業内容を確認できませんでした。"
        if topic == "報道・評判" and summary.get("reputation_summary"):
            score, scale = InvestigationFinding._score(summary)
            if score and Decimal(scale) == 5:
                value = Decimal(score)
                full = int(value)
                summary["reputation_stars"] = [
                    (
                        "full"
                        if index < full
                        else "half" if index == full and value > full else "empty"
                    )
                    for index in range(5)
                ]
        return summary

    def get(self, request, run_id=None):
        if run_id:
            if not request.user.is_superuser:
                raise PermissionDenied
            record = ObservationRepository.get_due_diligence(run_id)
            if record is None:
                raise Http404
            findings = []
            tools_by_topic = dict(
                zip(
                    DueDiligenceService.TOPICS,
                    (
                        "corporate_identity",
                        "administrative_sanctions",
                        "official_information",
                        "news_and_reputation",
                    ),
                )
            )
            for topic in DueDiligenceService.TOPICS:
                findings.append(
                    {
                        "topic": topic,
                        "summaries": [
                            self._display_summary(item, topic)
                            for item in record.due_diligence_findings
                            if item.get("topic") == topic
                            and item.get("status") in {"found", "insufficient"}
                            and item.get("conclusion")
                        ],
                        "calls": [
                            {
                                **call,
                                "has_sources": any(
                                    source.get("topic") == topic
                                    and source.get("kind") in {"search", "citation"}
                                    and source.get("call_id") == call.get("id")
                                    for source in record.evidence
                                ),
                            }
                            for call in record.calls
                            if call.get("name") == tools_by_topic[topic]
                        ],
                        "sources": [
                            source
                            for source in record.evidence
                            if source.get("topic") == topic
                            and source.get("kind") in {"search", "citation"}
                        ],
                    }
                )
                split_topics = {
                    "報道・評判": (
                        ("報道・企業発表", "news_summary"),
                        ("口コミ・評判", "reputation_summary"),
                    ),
                }
                if topic in split_topics:
                    combined = findings.pop()
                    for label, field in split_topics[topic]:
                        findings.append(
                            {
                                **combined,
                                "topic": label,
                                "shared_search": topic,
                                "summaries": [
                                    {
                                        **summary,
                                        "status": (
                                            "found"
                                            if summary.get(field)
                                            else "insufficient"
                                        ),
                                    }
                                    for summary in combined["summaries"]
                                ],
                            }
                        )
            retry_keys = {
                "法人実在性": "identity",
                "行政処分": "sanctions",
                "企業公式情報": "official",
                "報道・企業発表": "news",
                "口コミ・評判": "reputation",
            }
            for finding in findings:
                finding["retry_key"] = retry_keys[finding["topic"]]
                finding["can_retry"] = not any(
                    item.get("status") == "found" for item in finding["summaries"]
                )
            return render(
                request,
                "ai_agent/due_diligence_result.html",
                {"record": record, "findings": findings},
            )
        return render(
            request, "ai_agent/due_diligence.html", {"form": DueDiligenceForm()}
        )

    def post(self, request):
        if not request.user.is_superuser:
            raise PermissionDenied
        form = DueDiligenceForm(request.POST)
        if not form.is_valid():
            return render(
                request, "ai_agent/due_diligence.html", {"form": form}, status=400
            )

        def events():
            loop = asyncio.new_event_loop()
            data = form.cleaned_data
            purpose = "、".join(data["topics"])
            if data["purpose"]:
                purpose = (
                    f"{purpose}。{data['purpose']}" if purpose else data["purpose"]
                )
            iterator = DueDiligenceService().stream(
                company=data["company"],
                location=data["location"],
                purpose=purpose,
                corporate_number=data["corporate_number"],
            )
            run_id = None
            try:
                while True:
                    try:
                        event = loop.run_until_complete(anext(iterator))
                    except StopAsyncIteration:
                        break
                    if event["type"] == "run.started":
                        run_id = event["run_id"]
                    # Tool output and arguments may contain private or unsafe URLs.
                    payload = {
                        key: event[key]
                        for key in ("type", "run_id", "tool_name", "status")
                        if key in event
                    }
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
            finally:
                try:
                    loop.run_until_complete(iterator.aclose())
                finally:
                    loop.close()
                    if run_id:
                        ObservationRepository.interrupt(run_id)

        response = StreamingHttpResponse(
            events(), content_type="text/event-stream; charset=utf-8"
        )
        response["Cache-Control"] = "no-store"
        response["X-Accel-Buffering"] = "no"
        return response


class InvestigationRetryView(View):
    def post(self, request, run_id):
        if not request.user.is_superuser:
            raise PermissionDenied
        record = ObservationRepository.get_due_diligence(run_id)
        if record is None:
            raise Http404
        target = request.POST.get("target", "")
        if target not in InvestigationRetry.TARGETS:
            return JsonResponse({"error": "調査項目が不正です。"}, status=400)
        if record.status == "running":
            return JsonResponse(
                {"error": "調査が完了してから再調査してください。"}, status=409
            )
        inputs = record.investigation_input or {
            "company": request.POST.get("company", "").strip(),
            "location": request.POST.get("location", "").strip(),
            "purpose": request.POST.get("purpose", "").strip(),
        }
        if not inputs.get("purpose"):
            inputs["purpose"] = InvestigationRetry.TARGETS[target][0]
        if any(
            not isinstance(inputs.get(key), str)
            or not inputs[key].strip()
            or len(inputs[key]) > 100
            for key in ("company", "location", "purpose")
        ):
            return JsonResponse(
                {"error": "企業名と所在地を100文字以内で入力してください。"}, status=400
            )
        call_id = str(uuid4())
        try:
            result, finding = asyncio.run(
                asyncio.wait_for(
                    InvestigationRetry.search(
                        target,
                        inputs["company"],
                        inputs["location"],
                        inputs["purpose"],
                        call_id,
                        corporate_number=inputs.get("corporate_number", ""),
                    ),
                    timeout=90,
                )
            )
        except TimeoutError:
            return JsonResponse(
                {"error": "再調査がタイムアウトしました。元の結果は残っています。"},
                status=504,
            )
        except Exception:
            logger.exception("Investigation retry failed")
            return JsonResponse(
                {"error": "再調査を開始できませんでした。元の結果は残っています。"},
                status=502,
            )
        topic, tool_name = InvestigationRetry.TARGETS[target]
        if finding:
            display = DueDiligenceView._display_summary(finding, topic)
            target_field = {
                "news": "news_summary",
                "reputation": "reputation_summary",
            }.get(target)
            if display.get("status") != "found" or (
                target_field and not display.get(target_field)
            ):
                finding = None
        updated = ObservationRepository.save_investigation_retry(
            run_id, target, topic, tool_name, call_id, inputs, result, finding
        )
        if not result.get("success"):
            return JsonResponse(
                {"error": "再調査に失敗しました。元の結果は残っています。"}, status=502
            )
        return JsonResponse({"updated": updated})
