from ai_agent.models import ExecutionObservation
from ai_agent.domain.tools.due_diligence.search import DueDiligenceTools
from django.db import transaction
from django.utils import timezone
from urllib.parse import urlsplit, urlunsplit


class ObservationRepository:
    """Agent実行の観測記録を保存・取得する。"""

    @staticmethod
    def save_game(run, model_name, registered_tools, expected_chain):
        """入出力本文を除き実行IDで重複なく保存する。"""
        ObservationRepository.finish(
            run, "game", model_name, registered_tools, expected_chain
        )

    @staticmethod
    def start(
        run_id,
        domain,
        model_name,
        registered_tools,
        expected_chain=None,
        investigation_input=None,
    ):
        """実行開始を記録し、終了前の中断を判別できるようにする。"""
        ExecutionObservation.objects.get_or_create(
            run_id=run_id,
            defaults={
                "domain": domain,
                "model_name": model_name,
                "started_at": timezone.now(),
                "status": "running",
                "registered_tools": registered_tools,
                "calls": [],
                "investigation_input": investigation_input or {},
                "expected_chain": (
                    list(expected_chain) if expected_chain is not None else None
                ),
            },
        )

    @staticmethod
    @transaction.atomic
    def event(run_id, event):
        """同じToolイベントの重複を除き、結果未観測を保持する。"""
        record = ExecutionObservation.objects.select_for_update().get(pk=run_id)
        if record.status != "running":
            return
        call_id = event.get("call_id")
        if not call_id:
            return
        call = next((item for item in record.calls if item["id"] == call_id), None)
        if event["type"] == "tool.selected" and call is None:
            record.calls.append(
                {
                    "id": call_id,
                    "name": event.get("tool_name", ""),
                    "sequence": event.get("sequence", 0),
                    "succeeded": None,
                }
            )
        elif event["type"] in {"tool.completed", "tool.failed"} and call is not None:
            call["succeeded"] = event["type"] == "tool.completed"
        record.save(update_fields=["calls"])

    @staticmethod
    def interrupt(run_id):
        """未完了の実行を中断状態にする。"""
        ExecutionObservation.objects.filter(pk=run_id, status="running").update(
            status="interrupted", completed_at=timezone.now()
        )

    @staticmethod
    @transaction.atomic
    def finish(
        run,
        domain,
        model_name,
        registered_tools,
        expected_chain=None,
        evidence=None,
        call_reasons=None,
        due_diligence_findings=None,
    ):
        """実行結果を確定し、途中で観測した呼出を失わずに統合する。"""
        evidence = ObservationRepository._evidence(evidence or [])
        results = {result.call_id: result for result in run.tool_results}
        calls = []
        seen = set()
        for call in run.tool_calls:
            if call.call_id in seen:
                continue
            seen.add(call.call_id)
            result = results.get(call.call_id)
            calls.append(
                {
                    "id": call.call_id,
                    "name": call.name,
                    "sequence": call.sequence,
                    "succeeded": result.succeeded if result else None,
                    **(
                        {"reason": call_reasons[call.call_id]}
                        if call_reasons and call.call_id in call_reasons
                        else {}
                    ),
                }
            )
        (
            record,
            created,
        ) = ExecutionObservation.objects.select_for_update().get_or_create(
            run_id=run.run_id,
            defaults={
                "domain": domain,
                "model_name": model_name,
                "started_at": run.started_at,
                "completed_at": run.completed_at,
                "status": run.status.value,
                "registered_tools": registered_tools,
                "calls": calls,
                "expected_chain": (
                    list(expected_chain) if expected_chain is not None else None
                ),
                "usage": getattr(run, "usage", None),
                "evidence": evidence or [],
                "due_diligence_findings": due_diligence_findings or [],
            },
        )
        if not created and record.status == "running":
            calls_by_id = {call["id"]: call for call in record.calls}
            for call in calls:
                previous = calls_by_id.get(call["id"])
                if previous is None:
                    record.calls.append(call)
                elif call["succeeded"] is not None:
                    previous["succeeded"] = call["succeeded"]
                    if "reason" in call:
                        previous["reason"] = call["reason"]
            record.status = run.status.value
            record.started_at = run.started_at
            record.completed_at = run.completed_at
            record.usage = getattr(run, "usage", None)
            record.evidence = evidence or []
            record.due_diligence_findings = due_diligence_findings or []
            record.save(
                update_fields=[
                    "calls",
                    "status",
                    "started_at",
                    "completed_at",
                    "usage",
                    "evidence",
                    "due_diligence_findings",
                ]
            )

    @staticmethod
    def _evidence(items):
        """明示的な出典情報だけを保存し、危険なURLや不正な種別を拒否する。"""
        sanitized = []
        for item in items:
            if item.get("kind") == "unconfirmed":
                topic = item.get("topic", "")
                if not isinstance(topic, str) or not topic or len(topic) > 100:
                    raise ValueError("未確認の調査項目が不正です")
                sanitized.append({"kind": "unconfirmed", "topic": topic})
                continue
            url = item.get("url", "")
            parts = urlsplit(url)
            if (
                parts.scheme not in {"http", "https"}
                or not parts.hostname
                or parts.username
                or parts.password
            ):
                raise ValueError("出典URLは認証情報を含まないHTTP(S) URLが必要です")
            # 公的法人番号を除く任意のクエリ値は保存せず、追跡情報だけを除去する。
            url = (
                DueDiligenceTools._safe_url(url)
                if parts.query
                else urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
            )
            kind = item.get("kind")
            if kind not in {"search", "citation"}:
                raise ValueError("出典種別が不正です")
            topic = item.get("topic", "")
            if not isinstance(topic, str) or len(topic) > 100:
                raise ValueError("調査項目が不正です")
            sanitized.append(
                {
                    "url": url,
                    "host": parts.hostname.lower(),
                    "kind": kind,
                    "topic": topic,
                    "call_id": str(item.get("call_id", ""))[:128],
                }
            )
        return sanitized

    @staticmethod
    def get_due_diligence(run_id):
        """取引先調査の観測記録を実行 ID で取得する。"""
        return ExecutionObservation.objects.filter(
            run_id=run_id, domain="due_diligence"
        ).first()

    @staticmethod
    @transaction.atomic
    def save_investigation_retry(
        run_id, target, topic, tool_name, call_id, inputs, result, finding
    ):
        """再検索の観測を追加し、対象項目に有効な結果がある場合のみ更新する。"""
        record = ExecutionObservation.objects.select_for_update().get(
            run_id=run_id, domain="due_diligence"
        )
        record.investigation_input = inputs
        calls = record.calls or []
        calls.append(
            {
                "id": call_id,
                "name": tool_name,
                "origin": "retry",
                "sequence": max((item.get("sequence", 0) for item in calls), default=0)
                + 1,
                "succeeded": bool(result.get("success")),
                **(
                    {"reason": result["reason"]}
                    if not result.get("success") and result.get("reason")
                    else {}
                ),
            }
        )
        record.calls = calls
        evidence = record.evidence or []
        for kind, key in (("search", "sources"), ("citation", "citations")):
            for source in result.get(key, []):
                try:
                    additions = ObservationRepository._evidence(
                        [
                            {
                                "kind": kind,
                                "url": source.get("url", ""),
                                "topic": topic,
                                "call_id": call_id,
                            }
                        ]
                    )
                    for addition in additions:
                        addition["observed_at"] = timezone.now().isoformat()
                    evidence.extend(additions)
                except (TypeError, ValueError, AttributeError):
                    continue
        record.evidence = evidence
        usage = dict(record.usage or {})
        for key, value in result.get("usage", {}).items():
            if key in {"input_tokens", "output_tokens", "total_tokens"} and isinstance(
                value, int
            ):
                usage[key] = usage.get(key, 0) + value
        record.usage = usage or None
        findings = record.due_diligence_findings or []
        updated = False
        if finding and finding.get("status") == "found":
            if target in {"news", "reputation"}:
                fields = (
                    ("news_summary", "news_url", "news_kind")
                    if target == "news"
                    else (
                        "reputation_summary",
                        "reputation_url",
                        "reputation_score",
                        "reputation_scale",
                    )
                )
                if finding.get(fields[0]):
                    existing = next(
                        (item for item in findings if item.get("topic") == topic), None
                    )
                    if existing is None:
                        existing = {
                            "topic": topic,
                            "call_id": call_id,
                            "conclusion": "出典付きの情報を取得しました。",
                        }
                        findings.append(existing)
                    existing.update({key: finding.get(key, "") for key in fields})
                    existing["status"] = "found"
                    updated = True
            else:
                findings = [item for item in findings if item.get("topic") != topic]
                findings.append(finding)
                updated = True
        record.due_diligence_findings = findings
        record.save(
            update_fields=[
                "investigation_input",
                "calls",
                "evidence",
                "usage",
                "due_diligence_findings",
            ]
        )
        return updated

    @staticmethod
    def first_observed_at(domain):
        """ドメイン内の最初の観測開始日時を返す。"""
        return (
            ExecutionObservation.objects.filter(domain=domain)
            .order_by("started_at")
            .values_list("started_at", flat=True)
            .first()
        )

    @staticmethod
    def list(domain, start=None, end=None, status=None):
        """評価用の実行記録を扱う。"""
        records = ExecutionObservation.objects.filter(domain=domain)
        if start:
            records = records.filter(started_at__date__gte=start)
        if end:
            records = records.filter(started_at__date__lte=end)
        if status:
            records = records.filter(status=status)
        return list(records.order_by("-started_at", "-run_id"))
