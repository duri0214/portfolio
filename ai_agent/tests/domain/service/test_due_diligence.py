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


async def _empty_events():
    for item in ():
        yield item


async def _run_investigation(runner):
    async for event in DueDiligenceService(client=object(), runner=runner).stream(
        "会社", "東京", "取引"
    ):
        if event["type"] == "report.completed":
            return event["run"]
    raise AssertionError("調査の完了イベントがありません")


class DueDiligenceTest(TransactionTestCase):
    """取引先調査の検索制限と観測保存を確認する。"""

    def test_registered_tools_have_expected_names_and_domain(self):
        """入力: 調査用Tool群。処理: Toolを生成。期待値: 4種類の名前とドメインが維持される。"""
        tools = DueDiligenceTools(
            "会社", "東京", "取引", client=object()
        ).function_tools()

        self.assertEqual(
            [tool.name for tool in tools],
            [
                "corporate_identity",
                "administrative_sanctions",
                "official_information",
                "news_and_reputation",
            ],
        )
        self.assertTrue(all(tool.agent_domain == "due_diligence" for tool in tools))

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

    def test_sanction_requires_matching_source(self):
        """入力: 行政処分と出典。処理: 構造化。期待値: 引用が一致する場合のみ結果を表示する。"""
        source = "https://example.com/order"
        payload = {
            "status": "found",
            "conclusion": "行政処分を確認。",
            "sanction_summary": "措置命令を受けた。",
            "sanction_url": source,
        }
        result = InvestigationFinding.from_payload("行政処分", "c1", payload, [source])
        self.assertEqual(result.sanction_summary, "措置命令を受けた。")
        self.assertEqual(result.status, "found")
        missing = InvestigationFinding.from_payload("行政処分", "c1", payload, [])
        self.assertEqual(missing.status, "insufficient")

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

        with patch(
            "ai_agent.domain.tools.due_diligence.search.GbizCorporateLookup.verify",
            new_callable=AsyncMock,
            return_value=None,
        ):
            found = asyncio.run(
                exercise(
                    "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1234567890123"
                )
            )
            missing = asyncio.run(exercise("https://other.example/"))
        self.assertEqual(len(found["citations"]), 1)
        self.assertEqual(missing["citations"], [])
        self.assertEqual(missing["summary"], "")

    def test_candidate_number_is_adopted_after_official_identity_verification(self):
        """入力: 他の公的資料で見つけた候補番号。処理: gBizINFO で照合。期待値: 一致時だけ番号と出典を採用する。"""
        source = "https://www.caa.go.jp/notice/example.pdf"
        official = "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1010001125315"
        answer = json.dumps(
            {
                "status": "found",
                "conclusion": "法人を確認。",
                "corporate_number": "1010001125315",
                "source_url": source,
            }
        )
        response = SimpleNamespace(
            output=[
                SimpleNamespace(
                    type="web_search_call",
                    id="w1",
                    status="completed",
                    action=SimpleNamespace(sources=[SimpleNamespace(url=source)]),
                ),
                SimpleNamespace(
                    type="message",
                    content=[
                        SimpleNamespace(type="output_text", text=answer, annotations=[])
                    ],
                ),
            ],
            status="completed",
            incomplete_details=None,
        )
        client = SimpleNamespace(
            responses=SimpleNamespace(create=AsyncMock(return_value=response))
        )
        with patch(
            "ai_agent.domain.tools.due_diligence.search.GbizCorporateLookup.verify",
            new_callable=AsyncMock,
            return_value=official,
        ) as verify:
            result = asyncio.run(
                DueDiligenceTools(
                    "株式会社ツルハグループマーチャンダイジング",
                    "東京都港区",
                    "取引",
                    client,
                ).corporate_identity()
            )
        verify.assert_awaited_once_with(
            "1010001125315", "株式会社ツルハグループマーチャンダイジング", "東京都港区"
        )
        self.assertIn({"url": official}, result["citations"])
        finding = InvestigationFinding.from_payload(
            "法人実在性",
            "c1",
            json.loads(result["summary"]),
            [item["url"] for item in result["citations"]],
        )
        self.assertEqual(finding.corporate_number, "1010001125315")
        self.assertEqual(finding.corporate_url, official)
        with patch(
            "ai_agent.domain.tools.due_diligence.search.GbizCorporateLookup.verify",
            new_callable=AsyncMock,
            return_value=None,
        ):
            unverified = asyncio.run(
                DueDiligenceTools(
                    "株式会社別会社", "東京都港区", "取引", client
                ).corporate_identity()
            )
        self.assertEqual(json.loads(unverified["summary"])["status"], "insufficient")
        self.assertEqual(json.loads(unverified["summary"])["corporate_number"], "")
        response.output[0].action.sources = [SimpleNamespace(url=official)]
        response.output[1].content[0].text = json.dumps(
            {
                "status": "insufficient",
                "conclusion": "未確認。",
                "corporate_number": "",
                "source_url": official,
            }
        )
        with patch(
            "ai_agent.domain.tools.due_diligence.search.GbizCorporateLookup.verify",
            new_callable=AsyncMock,
            return_value=official,
        ):
            from_source = asyncio.run(
                DueDiligenceTools(
                    "株式会社ツルハグループマーチャンダイジング",
                    "東京都港区",
                    "取引",
                    client,
                ).corporate_identity()
            )
        self.assertEqual(
            json.loads(from_source["summary"])["corporate_number"], "1010001125315"
        )

    def test_identity_without_input_location_checks_discovered_address(self):
        """入力: 住所未入力と検索で得た法人番号・所在地。処理: gBizINFOで照合。期待値: 一致時だけ採用し不明なら未確認。"""
        official = "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1010001125315"
        answer = {
            "status": "found",
            "conclusion": "法人",
            "corporate_number": "1010001125315",
            "corporate_location": "東京都港区",
            "source_url": official,
        }
        message = SimpleNamespace(
            type="message",
            content=[
                SimpleNamespace(
                    type="output_text", text=json.dumps(answer), annotations=[]
                )
            ],
        )
        response = SimpleNamespace(
            output=[message], status="completed", incomplete_details=None
        )
        client = SimpleNamespace(
            responses=SimpleNamespace(create=AsyncMock(return_value=response))
        )
        tools = DueDiligenceTools("株式会社例", "", "取引", client)
        with patch(
            "ai_agent.domain.tools.due_diligence.search.GbizCorporateLookup.verify",
            new_callable=AsyncMock,
            return_value=official,
        ) as verify:
            result = asyncio.run(tools.corporate_identity())
        verify.assert_awaited_once_with("1010001125315", "株式会社例", "東京都港区")
        self.assertEqual(
            json.loads(result["summary"])["corporate_number"], "1010001125315"
        )
        self.assertEqual(tools.location, "東京都港区")
        answer["status"] = "insufficient"
        message.content[0].text = json.dumps(answer)
        tools = DueDiligenceTools("株式会社例", "", "取引", client)
        with patch(
            "ai_agent.domain.tools.due_diligence.search.GbizCorporateLookup.verify",
            new_callable=AsyncMock,
        ) as verify:
            result = asyncio.run(tools.corporate_identity())
        verify.assert_not_awaited()
        self.assertFalse(result["summary"])
        self.assertEqual(tools.location, "")

    def test_multiple_matching_public_candidates_remain_unconfirmed(self):
        """入力: 同名法人の異なる2番号。処理: 出典を照合。期待値: 複数一致なら特定しない。"""
        first = "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=3070001006474"
        second = "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1010701022299"
        response = SimpleNamespace(
            output=[
                SimpleNamespace(
                    type="web_search_call",
                    id="w",
                    status="completed",
                    action=SimpleNamespace(
                        sources=[
                            SimpleNamespace(url=first),
                            SimpleNamespace(url=second),
                        ]
                    ),
                ),
                SimpleNamespace(
                    type="message",
                    content=[
                        SimpleNamespace(
                            type="output_text",
                            text=json.dumps(
                                {
                                    "status": "insufficient",
                                    "conclusion": "未確認",
                                    "corporate_number": "",
                                    "corporate_location": "",
                                    "source_url": first,
                                }
                            ),
                            annotations=[],
                        )
                    ],
                ),
            ],
            status="completed",
            incomplete_details=None,
        )
        client = SimpleNamespace(
            responses=SimpleNamespace(create=AsyncMock(return_value=response))
        )
        with patch(
            "ai_agent.domain.tools.due_diligence.search.GbizCorporateLookup.verify",
            new_callable=AsyncMock,
            side_effect=lambda number, company, location: (
                first if number == "3070001006474" else second
            ),
        ):
            result = asyncio.run(
                DueDiligenceTools(
                    "株式会社カインズ", "", "法人情報", client
                ).corporate_identity()
            )
        self.assertEqual(json.loads(result["summary"])["status"], "insufficient")
        self.assertEqual(json.loads(result["summary"])["corporate_number"], "")
        with patch(
            "ai_agent.domain.tools.due_diligence.search.GbizCorporateLookup.verify",
            new_callable=AsyncMock,
            side_effect=[first, False],
        ):
            result = asyncio.run(
                DueDiligenceTools(
                    "株式会社カインズ", "", "法人情報", client
                ).corporate_identity()
            )
        self.assertEqual(json.loads(result["summary"])["status"], "insufficient")
        self.assertEqual(json.loads(result["summary"])["corporate_number"], "")

    def test_same_name_candidates_use_discovered_location(self):
        """入力: 同名法人2件と本店所在地。処理: それぞれ照合。期待値: 所在地も一致した番号だけ採用する。"""
        first = "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=3070001006474"
        second = "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1010701022299"
        response = SimpleNamespace(
            output=[
                SimpleNamespace(
                    type="web_search_call",
                    id="w",
                    status="completed",
                    action=SimpleNamespace(
                        sources=[
                            SimpleNamespace(url=first),
                            SimpleNamespace(url=second),
                        ]
                    ),
                ),
                SimpleNamespace(
                    type="message",
                    content=[
                        SimpleNamespace(
                            type="output_text",
                            text=json.dumps(
                                {
                                    "status": "found",
                                    "conclusion": "確認",
                                    "corporate_number": "3070001006474",
                                    "corporate_location": "埼玉県本庄市",
                                    "source_url": first,
                                }
                            ),
                            annotations=[],
                        )
                    ],
                ),
            ],
            status="completed",
            incomplete_details=None,
        )
        client = SimpleNamespace(
            responses=SimpleNamespace(create=AsyncMock(return_value=response))
        )

        async def verify(number, company, location):
            self.assertEqual(location, "埼玉県本庄市")
            return first if number == "3070001006474" else None

        with patch(
            "ai_agent.domain.tools.due_diligence.search.GbizCorporateLookup.verify",
            side_effect=verify,
        ):
            result = asyncio.run(
                DueDiligenceTools(
                    "カインズ", "", "法人情報", client
                ).corporate_identity()
            )
        self.assertEqual(
            json.loads(result["summary"])["corporate_number"], "3070001006474"
        )

    def test_selected_corporate_number_takes_precedence(self):
        """入力: 選択済み法人と同名の別法人の出典。処理: 照合。期待値: 選択した法人番号だけを照合する。"""
        first = "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=3070001006474"
        second = "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1010701022299"
        response = SimpleNamespace(
            output=[
                SimpleNamespace(
                    type="web_search_call",
                    id="w",
                    status="completed",
                    action=SimpleNamespace(sources=[SimpleNamespace(url=second)]),
                ),
                SimpleNamespace(
                    type="message",
                    content=[
                        SimpleNamespace(
                            type="output_text",
                            text=json.dumps(
                                {
                                    "status": "insufficient",
                                    "conclusion": "未確認",
                                    "corporate_number": "",
                                    "corporate_location": "",
                                    "source_url": second,
                                }
                            ),
                            annotations=[],
                        )
                    ],
                ),
            ],
            status="completed",
            incomplete_details=None,
        )
        client = SimpleNamespace(
            responses=SimpleNamespace(create=AsyncMock(return_value=response))
        )
        with patch(
            "ai_agent.domain.tools.due_diligence.search.GbizCorporateLookup.verify",
            new_callable=AsyncMock,
            return_value=first,
        ) as verify:
            result = asyncio.run(
                DueDiligenceTools(
                    "株式会社カインズ",
                    "埼玉県本庄市",
                    "法人情報",
                    client,
                    corporate_number="3070001006474",
                ).corporate_identity()
            )
        verify.assert_awaited_once_with(
            "3070001006474", "株式会社カインズ", "埼玉県本庄市"
        )
        self.assertEqual(
            json.loads(result["summary"])["corporate_number"], "3070001006474"
        )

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
            async def run_streamed(agent, input_text, *, max_turns):
                assert {tool.name for tool in agent.tools} == {
                    "corporate_identity",
                    "administrative_sanctions",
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
                    stream_events=_empty_events,
                    final_output="根拠のない信用判定",
                )

        run = asyncio.run(_run_investigation(Runner))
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
        self.assertIsNone(run.report.output)

    def test_search_failure_is_not_a_negative_finding(self):
        """入力: 検索 API の例外。処理: 調査 Tool。期待値: 失敗を返し該当なしとしない。"""
        create = AsyncMock(side_effect=TimeoutError())
        tools = DueDiligenceTools(
            "会社",
            "東京",
            "取引",
            SimpleNamespace(responses=SimpleNamespace(create=create)),
        )
        result = asyncio.run(tools.administrative_sanctions())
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
            async def run_streamed(agent, input_text, *, max_turns):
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
                    stream_events=_empty_events,
                    final_output="未確認",
                )

        run = asyncio.run(_run_investigation(Runner))
        call = ExecutionObservation.objects.get(pk=run.run_id).calls[0]
        self.assertFalse(call["succeeded"])
        self.assertEqual(call["reason"], "Web 検索の完了を確認できませんでした")

    def test_failed_agent_saves_unconfirmed_results(self):
        """入力: Agent の実行失敗。処理: 調査。期待値: 失敗と未確認項目を観測保存する。"""

        class Runner:
            @staticmethod
            async def run_streamed(agent, input_text, *, max_turns):
                raise RuntimeError("unavailable")

        run = asyncio.run(_run_investigation(Runner))
        record = ExecutionObservation.objects.get(pk=run.run_id)
        self.assertEqual(record.status, "failed")
        self.assertEqual(len(record.evidence), 4)
        self.assertTrue(all(item["kind"] == "unconfirmed" for item in record.evidence))
        self.assertIsNone(run.report.output)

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
