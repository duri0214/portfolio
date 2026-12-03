import json
from datetime import datetime, timezone
from dataclasses import asdict

from ai_agent.domain.dataprovider.gbiz import GbizCorporateLookup
from ai_agent.domain.service.safety import SafetyPolicy
from ai_agent.domain.tools.due_diligence.search import DueDiligenceTools
from ai_agent.domain.valueobject.investigation_finding import InvestigationFinding


class InvestigationRetry:
    """選択した調査項目を再検索し、出典付き結果を作る。"""

    TARGETS = {
        "identity": ("法人実在性", "corporate_identity"),
        "sanctions": ("行政処分", "administrative_sanctions"),
        "official": ("企業公式情報", "official_information"),
        "news": ("報道・評判", "news_and_reputation"),
        "reputation": ("報道・評判", "news_and_reputation"),
    }

    @classmethod
    async def search(
        cls,
        target,
        company,
        location,
        purpose,
        call_id,
        *,
        client=None,
        corporate_number="",
    ):
        """指定項目を検索し、結果と検証済みの構造化結果を返す。"""
        topic, tool_name = cls.TARGETS[target]
        policy = SafetyPolicy()
        if not policy.check_input(
            f"企業名: {company}\n所在地: {location}\n調査目的: {purpose}"
        ).allowed:
            return {"success": False, "reason": "入力を確認してください"}, None
        tools = DueDiligenceTools(
            company, location, purpose, client, corporate_number=corporate_number
        )
        if target in {"news", "reputation"}:
            result = await tools._search(
                topic, "対象法人の公開情報と出典を確認する。", focus=target
            )
        else:
            result = await getattr(tools, tool_name)()
        if not policy.check_tool_result(tool_name, result).allowed:
            return {
                "success": False,
                "reason": "検索結果を安全に表示できませんでした",
            }, None
        finding = None
        if result.get("success") and result.get("summary"):
            try:
                payload = json.loads(result["summary"])
                urls = [
                    item["url"]
                    for item in result.get("citations", [])
                    if item.get("url")
                ]
                candidate = InvestigationFinding.from_payload(
                    topic, call_id, payload, urls
                )
                if policy.check_output(candidate.conclusion).allowed:
                    finding = asdict(candidate)
                    if candidate.corporate_number:
                        corporate = await GbizCorporateLookup.get_candidate(
                            candidate.corporate_number
                        )
                        if corporate and corporate["url"] == candidate.corporate_url:
                            finding["corporate_details"] = {
                                key: corporate.get(key, "")
                                for key in (
                                    "business",
                                    "industry",
                                    "employees",
                                    "capital",
                                    "website",
                                )
                            }
                            finding["corporate_details_retrieved_at"] = datetime.now(
                                timezone.utc
                            ).isoformat()
                            finding["corporate_name"] = corporate["company"]
                            finding["corporate_location"] = corporate["location"]
            except (TypeError, ValueError, KeyError):
                pass
        return result, finding
