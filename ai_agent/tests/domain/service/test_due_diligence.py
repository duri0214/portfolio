import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from django.test import TransactionTestCase
from openai.types.responses import ResponseFunctionWebSearch, ResponseOutputMessage

from ai_agent.domain.service.due_diligence import DueDiligenceService
from ai_agent.domain.tools.due_diligence.search import DueDiligenceTools
from ai_agent.models import ExecutionObservation
from ai_agent.domain.valueobject.investigation_finding import InvestigationFinding


class DueDiligenceTest(TransactionTestCase):
    """取引先調査の検索制限と観測保存を確認する。"""

    def test_pending_response_is_retrieved_until_completion(self):
        """入力: 進行中の応答と完了応答。処理: 調査。期待値: 同じ応答を取得して完了まで待つ。"""
        pending = SimpleNamespace(status="in_progress", id="response-1")
        search = SimpleNamespace(
            type="web_search_call",
            id="ws",
            status="completed",
            action=SimpleNamespace(sources=[]),
        )
        complete = SimpleNamespace(
            status="completed",
            output=[
                search,
                SimpleNamespace(
                    type="message",
                    content=[
                        SimpleNamespace(
                            type="output_text",
                            text="answer",
                            annotations=[
                                SimpleNamespace(
                                    type="url_citation", url="https://example.com/"
                                )
                            ],
                        )
                    ],
                ),
            ],
            incomplete_details=None,
        )
        api = SimpleNamespace(
            create=AsyncMock(return_value=pending),
            retrieve=AsyncMock(return_value=complete),
        )
        with patch(
            "ai_agent.domain.tools.due_diligence.search.asyncio.sleep",
            new_callable=AsyncMock,
        ):
            result = asyncio.run(
                DueDiligenceTools(
                    "会社", "東京", "取引", SimpleNamespace(responses=api)
                ).corporate_identity()
            )
        self.assertTrue(result["success"])
        api.create.assert_awaited_once()
        api.retrieve.assert_awaited_once_with(
            "response-1", include=["web_search_call.action.sources"]
        )

    def test_report_and_reputation_require_separate_sources(self):
        """入力: 企業発表と口コミの出典。処理: 表示内容を構造化。期待値: 各項目を個別に照合する。"""
        press = "https://prtimes.jp/main/html/rd/p/000000001.000000001.html"
        review = "https://reviews.example.com/company"
        payload = {
            "status": "found",
            "conclusion": "情報があります。",
            "corporate_number": "",
            "news_kind": "news",
            "news_summary": "2025年に企業が新サービスを発表。",
            "news_url": press,
            "reputation_summary": "利用者が施工について評価。",
            "reputation_url": review,
        }
        finding = InvestigationFinding.from_payload(
            "報道・評判", "call", payload, [press]
        )
        self.assertEqual(finding.news_kind, "press_release")
        self.assertEqual(finding.news_url, press)
        self.assertEqual(finding.reputation_summary, "")
        finding = InvestigationFinding.from_payload(
            "報道・評判", "call", payload, [press, review]
        )
        self.assertEqual(finding.reputation_url, review)

    def test_license_and_sanction_are_independent(self):
        """入力: 許認可のみ出典あり。処理: 結果を構造化。期待値: 処分の情報不足で許認可を消さない。"""
        source = "https://example.com/license"
        payload = {
            "status": "found",
            "conclusion": "許認可を確認。",
            "corporate_number": "",
            "license_summary": "建設業の許可を取得。",
            "license_url": source,
            "sanction_summary": "処分がある",
            "sanction_url": "https://example.com/other",
        }
        result = InvestigationFinding.from_payload(
            "許認可・行政処分", "c1", payload, [source]
        )
        self.assertEqual(result.license_summary, "建設業の許可を取得。")
        self.assertEqual(result.license_url, source)
        self.assertEqual(result.sanction_summary, "")
        self.assertEqual(result.status, "found")

    def test_reputation_score_requires_valid_scale_and_source(self):
        """入力: 出典付き評価値と不正値。処理: 結果を構造化。期待値: 有効な数値だけ出典とともに表示する。"""
        source = "https://example.com/review"
        payload = {
            "status": "found",
            "conclusion": "口コミあり。",
            "corporate_number": "",
            "reputation_summary": "利用者の評価",
            "reputation_url": source,
            "reputation_score": "4.2",
            "reputation_scale": "5",
        }
        finding = InvestigationFinding.from_payload(
            "報道・評判", "c1", payload, [source]
        )
        self.assertEqual(
            (finding.reputation_score, finding.reputation_scale), ("4.2", "5")
        )
        invalid = InvestigationFinding.from_payload(
            "報道・評判", "c1", {**payload, "reputation_score": "8"}, [source]
        )
        self.assertEqual((invalid.reputation_score, invalid.reputation_scale), ("", ""))
        no_source = InvestigationFinding.from_payload("報道・評判", "c1", payload, [])
        self.assertEqual(
            (no_source.reputation_score, no_source.reputation_scale), ("", "")
        )

    def test_selected_source_must_match_observed_search_source(self):
        """入力: 構造化回答の根拠 URL。処理: 検索出典と照合。期待値: 観測済み URL だけ引用として採用する。"""

        async def exercise(selected):
            url = "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1234567890123"
            search = SimpleNamespace(
                type="web_search_call",
                id="ws",
                status="completed",
                action=SimpleNamespace(sources=[SimpleNamespace(url=url)]),
            )
            answer = json.dumps(
                {
                    "status": "found",
                    "conclusion": "法人情報を確認しました。",
                    "corporate_number": "1234567890123",
                    "source_url": selected,
                }
            )
            message = SimpleNamespace(
                type="message",
                content=[
                    SimpleNamespace(type="output_text", text=answer, annotations=[])
                ],
            )
            response = SimpleNamespace(
                output=[search, message], status="completed", incomplete_details=None
            )
            client = SimpleNamespace(
                responses=SimpleNamespace(create=AsyncMock(return_value=response))
            )
            return await DueDiligenceTools(
                "会社", "東京", "取引", client
            ).corporate_identity()

        found = asyncio.run(
            exercise("https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1234567890123")
        )
        missing = asyncio.run(exercise("https://other.example/"))
        self.assertEqual(len(found["citations"]), 1)
        self.assertEqual(missing["citations"], [])
        self.assertEqual(missing["summary"], "")

    def test_corporate_finding_requires_matching_public_citation(self):
        """入力: 法人番号と出典。処理: 調査結果を構造化。期待値: 公的出典と番号が一致するときだけリンクを返す。"""
        payload = {
            "status": "found",
            "conclusion": "法人を確認しました。",
            "corporate_number": "1234567890123",
        }
        source = "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1234567890123"
        finding = InvestigationFinding.from_payload(
            "法人実在性", "c1", payload, [source]
        )
        self.assertEqual(finding.corporate_number, "1234567890123")
        self.assertEqual(finding.corporate_url, source)
        self.assertEqual(finding.conclusion, "公的情報で該当法人を確認しました。")
        mismatch = InvestigationFinding.from_payload(
            "法人実在性", "c1", payload, ["https://example.com/"]
        )
        self.assertEqual(mismatch.status, "insufficient")
        self.assertEqual(mismatch.corporate_number, "")
        with self.assertRaises(ValueError):
            InvestigationFinding.from_payload(
                "報道・評判", "c1", {**payload, "conclusion": "<script>"}, [source]
            )

    def test_search_preserves_sources_and_limits_calls(self):
        """入力: 検索参照と引用。処理: 上限を超えて検索。期待値: 出典を区別し上限で停止する。"""
        search = ResponseFunctionWebSearch.model_validate(
            {
                "id": "ws-1",
                "status": "completed",
                "type": "web_search_call",
                "action": {
                    "type": "search",
                    "query": "会社",
                    "sources": [{"type": "url", "url": "https://example.com/source"}],
                },
            }
        )
        message = ResponseOutputMessage.model_validate(
            {
                "id": "m1",
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [
                    {
                        "type": "output_text",
                        "text": "調査結果",
                        "annotations": [
                            {
                                "type": "url_citation",
                                "url": "https://example.com/source",
                                "title": "source",
                                "start_index": 0,
                                "end_index": 4,
                            }
                        ],
                    }
                ],
            }
        )
        response = SimpleNamespace(output=[search, message])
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
        self.assertEqual(results[0]["summary"], "調査結果")
        self.assertEqual(create.await_count, 4)
        self.assertEqual(create.await_args.kwargs["reasoning"], {"effort": "low"})
        self.assertEqual(create.await_args.kwargs["max_output_tokens"], 2400)
        self.assertEqual(results[0]["sources"][0]["call_id"], "ws-1")
        self.assertEqual(
            results[0]["citations"][0]["url"], "https://example.com/source"
        )
        self.assertFalse(results[-1]["success"])

    def test_search_status_distinguishes_incomplete_and_failed(self):
        """入力: 検索の各状態。処理: 調査。期待値: 完了以外の理由を区別して返す。"""

        async def exercise(status):
            search = SimpleNamespace(
                type="web_search_call",
                id="ws",
                status=status,
                action=SimpleNamespace(sources=[]),
            )
            client = SimpleNamespace(
                responses=SimpleNamespace(
                    create=AsyncMock(return_value=SimpleNamespace(output=[search]))
                )
            )
            return await DueDiligenceTools(
                "会社", "東京", "取引", client
            ).corporate_identity()

        completed = asyncio.run(exercise("completed"))
        pending = asyncio.run(exercise("searching"))
        failed = asyncio.run(exercise("failed"))
        self.assertTrue(completed["success"])
        self.assertFalse(pending["success"])
        self.assertEqual(pending["reason"], "Web 検索が検索中のまま返されました")
        self.assertFalse(failed["success"])
        self.assertEqual(failed["reason"], "Web 検索が失敗しました")

    def test_completed_response_with_searching_item_and_citation(self):
        """入力: 全体が完了し、検索状態が searching の出典付き回答。処理: 調査。期待値: 回答を返す。"""
        search = SimpleNamespace(
            type="web_search_call",
            id="ws",
            status="searching",
            action=SimpleNamespace(sources=[]),
        )
        annotation = SimpleNamespace(
            type="url_citation", url="https://example.com/company"
        )
        part = SimpleNamespace(
            type="output_text", text="法人番号 1234567890123", annotations=[annotation]
        )
        message = SimpleNamespace(type="message", content=[part])
        response = SimpleNamespace(
            output=[search, message], status="completed", incomplete_details=None
        )
        client = SimpleNamespace(
            responses=SimpleNamespace(create=AsyncMock(return_value=response))
        )
        result = asyncio.run(
            DueDiligenceTools("会社", "東京", "取引", client).corporate_identity()
        )
        self.assertTrue(result["success"])
        self.assertIn("1234567890123", result["summary"])

    def test_incomplete_response_is_not_reported_as_success(self):
        """入力: 検索完了後に出力上限で中断。処理: 調査。期待値: 失敗理由を返す。"""
        search = SimpleNamespace(
            type="web_search_call",
            id="ws",
            status="completed",
            action=SimpleNamespace(sources=[]),
        )
        response = SimpleNamespace(
            output=[search],
            incomplete_details=SimpleNamespace(reason="max_output_tokens"),
        )
        client = SimpleNamespace(
            responses=SimpleNamespace(create=AsyncMock(return_value=response))
        )
        result = asyncio.run(
            DueDiligenceTools("会社", "東京", "取引", client).corporate_identity()
        )
        self.assertFalse(result["success"])
        self.assertEqual(result["reason"], "応答が出力トークン上限に達しました")

    def test_service_saves_sources_without_unverified_judgment(self):
        """入力: Tool 呼出と検索・引用のモック。処理: 取引先調査を実行。期待値: 出典を保存し判断を未確認とする。"""
        payload = {
            "topic": "法人実在性",
            "success": True,
            "summary": json.dumps(
                {
                    "status": "found",
                    "conclusion": "法人情報を取得しました。",
                    "corporate_number": "1234567890123",
                }
            ),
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
        self.assertEqual(record.domain, "due_diligence")
        self.assertEqual(record.due_diligence_findings[0]["status"], "insufficient")
        self.assertEqual(
            record.due_diligence_findings[0]["conclusion"],
            "法人番号を確認できませんでした。",
        )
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
        for status in ("確認済み", "懸念あり"):
            assessed = DueDiligenceService.assess(
                run,
                "法人実在性",
                status,
                "所在地を照合",
                "https://example.com/b",
                identity_verified=True,
            )
            self.assertEqual(assessed.report.output["items"][0]["status"], status)
        with self.assertRaises(ValueError):
            DueDiligenceService.assess(
                run,
                "法人実在性",
                "確認済み",
                "照合",
                "https://example.com/b",
                identity_verified=False,
            )
        with self.assertRaises(ValueError):
            DueDiligenceService.assess(
                run,
                "法人実在性",
                "確認済み",
                "照合",
                "https://other.example/",
                identity_verified=True,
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

    def test_failed_tool_reason_is_saved_with_observation(self):
        """入力: 未完了の検索結果。処理: Agent 実行。期待値: 観測記録に理由を保存する。"""
        payload = {
            "topic": "法人実在性",
            "success": False,
            "reason": "Web 検索の完了を確認できませんでした",
            "sources": [],
            "citations": [],
        }

        class Runner:
            @staticmethod
            async def run(agent, input_text, *, max_turns):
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
                    final_output="未確認",
                )

        run = asyncio.run(
            DueDiligenceService(client=object(), runner=Runner).run(
                "会社", "東京", "取引"
            )
        )
        call = ExecutionObservation.objects.get(pk=run.run_id).calls[0]
        self.assertFalse(call["succeeded"])
        self.assertEqual(call["reason"], "Web 検索の完了を確認できませんでした")

    def test_failed_agent_saves_unconfirmed_results(self):
        """入力: Agent の実行失敗。処理: 調査。期待値: 失敗と未確認項目を観測保存する。"""

        class Runner:
            @staticmethod
            async def run(agent, input_text, *, max_turns):
                raise RuntimeError("unavailable")

        run = asyncio.run(
            DueDiligenceService(client=object(), runner=Runner).run(
                "会社", "東京", "取引"
            )
        )
        record = ExecutionObservation.objects.get(pk=run.run_id)
        self.assertEqual(record.status, "failed")
        self.assertEqual(len(record.evidence), 4)
        self.assertTrue(all(item["kind"] == "unconfirmed" for item in record.evidence))
        self.assertTrue(
            all(item["status"] == "未確認" for item in run.report.output["items"])
        )

    def test_unsafe_urls_are_not_returned_to_agent(self):
        """入力: クエリ・認証情報・断片付き URL。処理: URL の検証。期待値: 秘密を返さない。"""
        self.assertIsNone(DueDiligenceTools._safe_url("https://example.com/a?q=secret"))
        self.assertEqual(
            DueDiligenceTools._safe_url("https://example.com/a?utm_source=chatgpt.com"),
            "https://example.com/a",
        )
        self.assertEqual(
            DueDiligenceTools._safe_url(
                "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1234567890123&utm_source=chatgpt.com"
            ),
            "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1234567890123",
        )
        self.assertIsNone(
            DueDiligenceTools._safe_url(
                "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1234567890123&token=secret"
            )
        )
        self.assertIsNone(DueDiligenceTools._safe_url("https://user:pass@example.com/"))
        self.assertEqual(
            DueDiligenceTools._safe_url("https://example.com/a#secret"),
            "https://example.com/a",
        )
