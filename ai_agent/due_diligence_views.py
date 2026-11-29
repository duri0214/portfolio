import asyncio
import json

from django import forms
from django.core.exceptions import PermissionDenied
from django.http import Http404, StreamingHttpResponse
from django.shortcuts import render
from django.views import View

from ai_agent.domain.repository.observations import ObservationRepository
from ai_agent.domain.service.due_diligence import DueDiligenceService


class DueDiligenceForm(forms.Form):
    company = forms.CharField(
        label="企業名",
        max_length=100,
        strip=True,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "例：株式会社カインズ"}
        ),
        help_text="調査する法人の正式名称を入力してください。",
    )
    location = forms.CharField(
        label="所在地",
        max_length=100,
        strip=True,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "例：埼玉県本庄市"}
        ),
        help_text="同名の別会社と区別するため、本社などの所在地を入力してください。都道府県・市区町村までで構いません。",
    )
    purpose = forms.CharField(
        label="調査目的・確認したいこと",
        max_length=100,
        strip=True,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "例：リフォームの依頼前に事業内容や行政処分を確認したい",
            }
        ),
        help_text="調査する理由や気になる項目を具体的に入力してください。信用できるかの最終判断は人が行います。",
    )


class DueDiligenceView(View):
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
                        "licenses_and_sanctions",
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
                            item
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
            iterator = DueDiligenceService().stream(**form.cleaned_data)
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
