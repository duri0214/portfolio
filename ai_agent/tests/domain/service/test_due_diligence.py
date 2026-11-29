import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

from django.test import TransactionTestCase

from ai_agent.domain.service.due_diligence import DueDiligenceService
from ai_agent.domain.tools.due_diligence.search import DueDiligenceTools
from ai_agent.models import ExecutionObservation


class DueDiligenceTest(TransactionTestCase):
    """DD の検索制限と観測保存を確認する。"""

    def test_search_preserves_sources_and_limits_calls(self):
        """入力: 検索参照と引用。処理: 上限を超えて検索。期待値: 出典を区別し上限で停止する。"""
        action = SimpleNamespace(
            sources=[SimpleNamespace(url="https://example.com/source")]
        )
        citation = SimpleNamespace(
            type="url_citation", url="https://example.com/source", title="source"
        )
        response = SimpleNamespace(
            output=[
                SimpleNamespace(
                    type="web_search_call", id="ws-1", status="completed", action=action
                ),
                SimpleNamespace(
                    type="message",
                    content=[
                        SimpleNamespace(type="output_text", annotations=[citation])
                    ],
                ),
            ]
        )
        create = AsyncMock(return_value=response)
        tools = DueDiligenceTools(
            "会社",
            "東京",
            "取引",
            SimpleNamespace(responses=SimpleNamespace(create=create)),
        )

        async def exercise():
            return [await tools.corporate_identity() for _ in range(5)]

        results = asyncio.run(exercise())
        self.assertEqual(create.await_count, 4)
        self.assertEqual(results[0]["sources"][0]["call_id"], "ws-1")
        self.assertEqual(
            results[0]["citations"][0]["url"], "https://example.com/source"
        )
        self.assertFalse(results[-1]["success"])

    def test_service_saves_sources_without_unverified_judgment(self):
        """入力: Tool 呼出と検索・引用のモック。処理: DD 実行。期待値: 出典を保存し判断を未確認とする。"""
        payload = {
            "topic": "法人実在性",
            "success": True,
            "sources": [{"url": "https://example.com/a?x=secret"}],
            "citations": [{"url": "https://example.com/b"}],
        }

        class Runner:
            @staticmethod
            async def run(agent, input_text, *, max_turns):
                assert {tool.name for tool in agent.tools} == {
                    "corporate_identity",
                    "licenses_and_sanctions",
                    "official_information",
                    "news_and_reputation",
                }
                return SimpleNamespace(
                    new_items=[
                        SimpleNamespace(
                            type="tool_call_item",
                            raw_item={
                                "call_id": "c1",
                                "name": "corporate_identity",
                                "arguments": "{}",
                            },
                        ),
                        SimpleNamespace(
                            type="tool_call_output_item",
                            raw_item={"call_id": "c1", "output": json.dumps(payload)},
                        ),
                    ],
                    raw_responses=[],
                    final_output="根拠のない信用判定",
                )

        run = asyncio.run(
            DueDiligenceService(client=object(), runner=Runner).run(
                "会社", "東京", "取引"
            )
        )
        record = ExecutionObservation.objects.get(pk=run.run_id)
        self.assertEqual(record.domain, "dd")
        self.assertEqual(record.calls[0]["name"], "corporate_identity")
        self.assertEqual(
            {item["kind"] for item in record.evidence},
            {"search", "citation", "unconfirmed"},
        )
        self.assertNotIn("secret", str(record.evidence))
        self.assertNotIn("信用判定", str(run.report.output))
        self.assertTrue(
            all(item["status"] == "未確認" for item in run.report.output["items"])
        )

    def test_search_failure_is_not_a_negative_finding(self):
        """入力: 検索 API の例外。処理: 調査 Tool。期待値: 失敗を返し該当なしとしない。"""
        create = AsyncMock(side_effect=TimeoutError())
        tools = DueDiligenceTools(
            "会社",
            "東京",
            "取引",
            SimpleNamespace(responses=SimpleNamespace(create=create)),
        )
        result = asyncio.run(tools.licenses_and_sanctions())
        self.assertFalse(result["success"])
        self.assertNotIn("該当なし", str(result))

    def test_unsafe_urls_are_not_returned_to_agent(self):
        """入力: クエリ・認証情報・断片付き URL。処理: URL の検証。期待値: 秘密を返さない。"""
        self.assertIsNone(DueDiligenceTools._safe_url("https://example.com/a?q=secret"))
        self.assertIsNone(DueDiligenceTools._safe_url("https://user:pass@example.com/"))
        self.assertEqual(
            DueDiligenceTools._safe_url("https://example.com/a#secret"),
            "https://example.com/a",
        )
