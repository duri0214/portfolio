from urllib.parse import urlsplit, urlunsplit

from ai_agent.domain.tools.due_diligence.search import DueDiligenceTools
from ai_agent.domain.valueobject.execution_usage import ExecutionUsage


class InvestigationResult:
    """Validate evidence and merge investigation results."""

    @staticmethod
    def evidence(items):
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
    def apply_retry(
        evidence,
        usage_value,
        findings,
        target,
        topic,
        call_id,
        result,
        finding,
        observed_at,
    ):
        """Merge a retry into the latest observation."""
        evidence = evidence or []
        for kind, key in (("search", "sources"), ("citation", "citations")):
            for source in result.get(key, []):
                try:
                    additions = InvestigationResult.evidence(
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
                        addition["observed_at"] = observed_at
                    evidence.extend(additions)
                except (TypeError, ValueError, AttributeError):
                    continue
        usage = ExecutionUsage.from_stored(usage_value)
        tool_usage = ExecutionUsage.from_mapping(result.get("usage")).tokens_only()
        usage_value = usage.add(tool_usage).to_dict() or None
        findings = findings or []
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
        return evidence, usage_value, findings, updated
