import json
import importlib
import os
from datetime import datetime, timezone as utc_timezone
from unittest.mock import AsyncMock, patch

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import connection
from types import SimpleNamespace
from django.test import TestCase, Client, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from ai_agent.domain.valueobject.agent_execution import (
    AgentRun,
    AgentRunStatus,
    Report,
    ToolCall,
    ToolResult,
)
from ai_agent.models import ExecutionObservation
from ai_agent.migrations._investigation_domain import migrate_investigation_domain


class DueDiligenceViewTest(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username="investigation-admin", password="pass"
        )

    def test_missing_results_and_retry_method(self):
        """シナリオ:
        - 入力: 存在しない調査 ID と再調査 URL。
        - 処理: 管理者として各 URL に GET する。
        - 期待値: 結果・候補は 404、POST 専用の再調査は 405 を返す。
        """
        self.client.force_login(self.admin)
        for name in ("due_diligence_result", "corporate_candidates"):
            with self.subTest(name=name):
                self.assertEqual(
                    self.client.get(
                        reverse(f"agt:{name}", args=["e2e-missing"])
                    ).status_code,
                    404,
                )
        self.assertEqual(
            self.client.get(
                reverse("agt:due_diligence_retry", args=["example"])
            ).status_code,
            405,
        )

    def test_permissions_validation_and_csrf(self):
        """入力: 未認証・管理者の不正入力。処理: 調査を要求。期待値: 権限・CSRF・入力を検証する。"""
        url = reverse("agt:due_diligence")
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url, {}).status_code, 400)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        self.assertEqual(csrf_client.post(url, {}).status_code, 403)

    def test_company_only_starts_investigation(self):
        """入力: 企業名のみ。処理: 画面表示と調査開始。期待値: チェック欄なしで既定の目的を渡す。"""
        url = reverse("agt:due_diligence")
        self.client.force_login(self.admin)
        page = self.client.get(url)
        self.assertNotContains(page, 'name="topics"')
        self.assertNotContains(page, 'name="location"')
        self.assertContains(page, 'name="purpose"')
        received = []

        async def stream(*args, **kwargs):
            received.append(kwargs)
            yield {"type": "report.completed", "run_id": "company-only"}

        with patch("ai_agent.due_diligence_views.DueDiligenceService.stream", stream):
            response = self.client.post(url, {"company": "会社"})
            self.assertEqual(response.status_code, 200)
            b"".join(response.streaming_content)
        self.assertEqual(received[0]["purpose"], "取引先の公開情報調査")

    def test_unconfirmed_company_shows_formal_name_suggestion(self):
        """入力: 略称と正式名称の未確認結果。処理: 結果を表示。期待値: 正式名称の確認と適切な入力例を案内する。"""
        record = ExecutionObservation.objects.create(
            run_id="unconfirmed-name",
            domain="due_diligence",
            model_name="model",
            started_at=timezone.now(),
            completed_at=timezone.now(),
            status="completed",
            registered_tools=[],
            calls=[],
            investigation_input={"company": "カインズ"},
            due_diligence_findings=[
                {
                    "topic": "法人実在性",
                    "status": "insufficient",
                    "conclusion": "法人番号を確認できませんでした。",
                }
            ],
        )
        self.client.force_login(self.admin)
        url = reverse("agt:due_diligence_result", args=[record.run_id])
        response = self.client.get(url)
        self.assertContains(response, 'id="corporate-candidates"')
        self.assertContains(response, "入力された企業名：カインズ")
        self.assertContains(response, "株式会社カインズ")
        self.assertContains(response, "法人格を含む正式名称を確認して")
        record.investigation_input = {"company": "株式会社カインズ"}
        record.save(update_fields=["investigation_input"])
        response = self.client.get(url)
        self.assertContains(response, "法人格を含む正式名称を確認して")
        self.assertNotContains(response, "株式会社株式会社カインズ")

    def test_select_corporation_from_recorded_sources(self):
        """入力: 同名法人2件の出典。処理: 候補表示と選択。期待値: 番号・所在地を示し選択を次の調査へ渡す。"""
        urls = [
            "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=3070001006474",
            "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1010701022299",
        ]
        record = ExecutionObservation.objects.create(
            run_id="candidates",
            domain="due_diligence",
            model_name="model",
            started_at=timezone.now(),
            status="completed",
            registered_tools=[],
            calls=[],
            investigation_input={
                "company": "カインズ",
                "purpose": "法人情報、ホームセンター",
            },
            evidence=[
                {"topic": "法人実在性", "kind": "search", "url": url} for url in urls
            ],
        )
        self.client.force_login(self.admin)
        url = reverse("agt:corporate_candidates", args=[record.run_id])

        async def fetch(number):
            return {
                "number": number,
                "company": "株式会社カインズ",
                "location": (
                    "埼玉県本庄市" if number == "3070001006474" else "東京都品川区"
                ),
                "url": urls[0] if number == "3070001006474" else urls[1],
                "business": "ホームセンター経営" if number == "3070001006474" else "",
                "employees": "10,130人" if number == "3070001006474" else "",
            }

        with patch(
            "ai_agent.due_diligence_views.GbizCorporateLookup.get_candidate",
            side_effect=fetch,
        ):
            response = self.client.get(url)
        candidates = response.json()["candidates"]
        self.assertEqual(
            [item["number"] for item in candidates], ["3070001006474", "1010701022299"]
        )
        self.assertEqual(candidates[0]["location"], "埼玉県本庄市")
        self.assertEqual(candidates[0]["employees"], "10,130人")
        self.assertEqual(candidates[0]["matched_terms"], ["ホームセンター"])
        self.assertEqual(candidates[1]["employees"], "")
        self.assertIn("retrieved_at", response.json())
        received = []

        async def stream(*args, **kwargs):
            received.append(kwargs)
            yield {"type": "report.completed", "run_id": "selected-run"}

        with patch("ai_agent.due_diligence_views.DueDiligenceService.stream", stream):
            selected = self.client.post(url, {"candidate": candidates[0]["token"]})
            self.assertEqual(selected.status_code, 200)
            self.assertIn(b"report.completed", b"".join(selected.streaming_content))
        self.assertEqual(received[0]["corporate_number"], "3070001006474")
        self.assertEqual(received[0]["location"], "埼玉県本庄市")
        self.assertEqual(received[0]["purpose"], "法人情報、ホームセンター")
        self.assertEqual(
            self.client.post(
                url, {"candidate": candidates[0]["token"] + "x"}
            ).status_code,
            400,
        )

    def test_candidate_requires_admin_and_known_sources(self):
        """入力: 権限のない利用者と不正な選択。処理: 候補APIへアクセス。期待値: 権限や署名を検証する。"""
        record = ExecutionObservation.objects.create(
            run_id="candidate-auth",
            domain="due_diligence",
            model_name="model",
            started_at=timezone.now(),
            status="completed",
            registered_tools=[],
            calls=[],
            evidence=[],
        )
        url = reverse("agt:corporate_candidates", args=[record.run_id])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.post(url, {"candidate": "invalid"}).status_code, 400
        )
        self.assertEqual(self.client.get(url).json()["candidates"], [])

    def test_saved_result_requires_admin_and_does_not_execute(self):
        """入力: 保存済み取引先調査 観測。処理: 結果を再表示。期待値: 権限を検証し Agent を再実行しない。"""
        ExecutionObservation.objects.create(
            run_id="run1",
            domain="due_diligence",
            model_name="model",
            started_at=timezone.now(),
            completed_at=timezone.now(),
            status="completed",
            registered_tools=[],
            calls=[],
            due_diligence_findings=[
                {
                    "topic": "法人実在性",
                    "status": "found",
                    "conclusion": "該当法人を確認しました。",
                    "corporate_number": "1234567890123",
                    "corporate_url": "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1234567890123",
                    "corporate_name": "株式会社カインズ",
                    "corporate_location": "埼玉県本庄市",
                    "corporate_details": {
                        "business": "ホームセンター経営",
                        "employees": "10,130人",
                    },
                    "corporate_details_retrieved_at": "2026-12-03T12:00:00+00:00",
                    "call_id": "c1",
                }
            ],
            evidence=[
                {
                    "kind": "citation",
                    "topic": "法人実在性",
                    "url": "https://example.com/",
                    "host": "example.com",
                    "call_id": "c1",
                }
            ],
        )
        url = reverse("agt:due_diligence_result", args=["run1"])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.admin)
        with patch("ai_agent.due_diligence_views.DueDiligenceService.stream") as stream:
            response = self.client.get(url)
        self.assertContains(response, "https://example.com/")
        self.assertContains(response, "該当法人を確認しました。")
        self.assertNotContains(response, 'id="corporate-candidates"')
        self.assertContains(response, "1234567890123")
        self.assertContains(response, "確認した法人情報")
        self.assertContains(response, "株式会社カインズ")
        self.assertContains(response, "本店所在地：埼玉県本庄市")
        self.assertContains(response, "ホームセンター経営")
        self.assertContains(response, "10,130人")
        self.assertContains(response, "情報未取得")
        self.assertContains(response, "出典: gBizINFO（経済産業省）")
        self.assertContains(
            response,
            '<a class="badge text-bg-light border" href="https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1234567890123" target="_blank" rel="noopener noreferrer">出典: gBizINFO（経済産業省）</a>',
            html=True,
        )
        self.assertNotContains(response, "gBizINFO は経済産業省の法人情報サイトです")
        self.assertContains(
            response,
            "https://www.tdb.co.jp/service/u/1005.jsp?companyNumber=1234567890123",
        )
        self.assertContains(
            response, "掲載の有無や会社情報の購入はリンク先でご確認ください"
        )
        self.assertContains(response, "法人番号とリンク URL の番号が一致しています")
        self.assertContains(response, 'role="tab"', count=5)
        self.assertContains(response, 'role="tabpanel"', count=5)
        self.assertContains(response, 'id="finding-tab-1"')
        self.assertContains(response, 'id="finding-panel-1"')
        self.assertNotContains(response, "<script>alert(1)</script>")
        stream.assert_not_called()
        self.assertEqual(
            self.client.get(
                reverse("agt:due_diligence_result", args=["missing"])
            ).status_code,
            404,
        )

    def test_saved_domain_migrates_without_legacy_routes(self):
        """入力: 旧ドメインの保存済み結果。処理: 値を移行して画面を開く。期待値: 新 URL で結果を表示し旧 URL は存在しない。"""
        record = ExecutionObservation.objects.create(
            run_id="migrated-run",
            domain="dd",
            model_name="model",
            started_at=timezone.now(),
            completed_at=timezone.now(),
            status="completed",
            registered_tools=[],
            calls=[],
            due_diligence_findings=[
                {
                    "topic": "法人実在性",
                    "status": "insufficient",
                    "conclusion": "保存された調査結果",
                }
            ],
        )
        migrate_investigation_domain(apps, SimpleNamespace(connection=connection))
        record.refresh_from_db()
        self.assertEqual(record.domain, "due_diligence")
        self.assertEqual(
            record.due_diligence_findings[0]["conclusion"], "保存された調査結果"
        )
        self.client.force_login(self.admin)
        self.assertContains(
            self.client.get(reverse("agt:due_diligence_result", args=[record.run_id])),
            "保存された調査結果",
        )
        self.assertEqual(self.client.get("/ai_agent/dd/migrated-run/").status_code, 404)
        self.assertContains(
            self.client.get(reverse("agt:evaluation"), {"domain": "due_diligence"}),
            record.run_id,
        )

    def test_saved_sanctions_are_migrated_without_license_sources(self):
        """入力: 旧項目の行政処分と許認可の出典。処理: 新項目へ移行。期待値: 処分とその出典を維持する。"""
        order = "https://example.com/order"
        license_url = "https://example.com/license"
        record = ExecutionObservation.objects.create(
            run_id="migrated-sanction",
            domain="due_diligence",
            model_name="model",
            started_at=timezone.now(),
            status="completed",
            registered_tools=["licenses_and_sanctions"],
            calls=[{"id": "c1", "name": "licenses_and_sanctions", "succeeded": True}],
            due_diligence_findings=[
                {
                    "topic": "許認可・行政処分",
                    "status": "found",
                    "call_id": "c1",
                    "conclusion": "行政処分あり",
                    "sanction_summary": "措置命令あり。",
                    "sanction_url": order,
                }
            ],
            evidence=[
                {
                    "topic": "許認可・行政処分",
                    "kind": "citation",
                    "call_id": "c1",
                    "url": order,
                },
                {
                    "topic": "許認可・行政処分",
                    "kind": "citation",
                    "call_id": "c1",
                    "url": license_url,
                },
            ],
        )
        migration = importlib.import_module(
            "ai_agent.migrations.0010_migrate_administrative_sanctions"
        )
        migration.migrate_sanctions(apps, SimpleNamespace(connection=connection))
        record.refresh_from_db()
        self.assertEqual(record.due_diligence_findings[0]["topic"], "行政処分")
        self.assertEqual(record.calls[0]["name"], "administrative_sanctions")
        sources = [
            item["url"] for item in record.evidence if item["topic"] == "行政処分"
        ]
        self.assertEqual(sources, [order])

    def test_news_and_reputation_render_independently(self):
        """入力: 企業発表と口コミの結果。処理: 調査画面を表示。期待値: 各要約と出典を別々に表示する。"""
        press = "https://prtimes.jp/main/html/rd/p/000000001.000000001.html"
        review = "https://reviews.example.com/company"
        ExecutionObservation.objects.create(
            run_id="news-result",
            domain="due_diligence",
            model_name="model",
            started_at=timezone.now(),
            completed_at=timezone.now(),
            status="completed",
            registered_tools=[],
            calls=[],
            evidence=[],
            due_diligence_findings=[
                {
                    "topic": "報道・評判",
                    "status": "found",
                    "conclusion": "情報あり",
                    "news_kind": "press_release",
                    "news_summary": "2025年に新サービスを発表。",
                    "news_url": press,
                    "reputation_summary": "利用者が施工を評価。",
                    "reputation_url": review,
                    "reputation_score": "4.2",
                    "reputation_scale": "5",
                }
            ],
        )
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse("agt:due_diligence_result", args=["news-result"])
        )
        for value in (
            "企業発表",
            "AI要約・出典未照合",
            "2025年に新サービスを発表。",
            "利用者が施工を評価。",
            "4.2",
            press,
            review,
        ):
            self.assertContains(response, value)
        self.assertContains(response, 'class="fas fa-star"', count=4)
        self.assertContains(response, 'class="fas fa-star-half-alt"', count=1)
        self.assertContains(response, "5点満点中 4.2 点")
        tabs = response.context["findings"]
        self.assertEqual(
            [tab["topic"] for tab in tabs[-2:]], ["報道・企業発表", "口コミ・評判"]
        )
        self.assertTrue(
            all(tab["summaries"][0]["status"] == "found" for tab in tabs[-2:])
        )

        record = ExecutionObservation.objects.get(run_id="news-result")
        record.due_diligence_findings[0]["reputation_score"] = "9"
        record.due_diligence_findings[0]["reputation_scale"] = "10"
        record.save(update_fields=["due_diligence_findings"])
        response = self.client.get(
            reverse("agt:due_diligence_result", args=["news-result"])
        )
        self.assertContains(response, "/ 10")
        self.assertNotContains(response, 'class="fas fa-star"')

        record.due_diligence_findings[0]["reputation_summary"] = ""
        record.save(update_fields=["due_diligence_findings"])
        response = self.client.get(
            reverse("agt:due_diligence_result", args=["news-result"])
        )
        self.assertEqual(
            response.context["findings"][-2]["summaries"][0]["status"], "found"
        )
        self.assertEqual(
            response.context["findings"][-1]["summaries"][0]["status"], "insufficient"
        )

    def test_sanction_and_agent_status_are_displayed(self):
        """入力: 出典付きの行政処分と完了状態。処理: 結果を表示。期待値: 日本語バッジと行政処分を表示する。"""
        ExecutionObservation.objects.create(
            run_id="license-result",
            domain="due_diligence",
            model_name="model",
            started_at=timezone.now(),
            completed_at=timezone.now(),
            status="completed",
            registered_tools=[],
            calls=[],
            evidence=[],
            due_diligence_findings=[
                {
                    "topic": "行政処分",
                    "status": "found",
                    "conclusion": "行政処分あり",
                    "sanction_summary": "措置命令を受けた。",
                    "sanction_url": "https://example.com/order",
                }
            ],
        )
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse("agt:due_diligence_result", args=["license-result"])
        )
        self.assertContains(response, "措置命令を受けた。")
        self.assertContains(
            response, '<span class="badge text-bg-success">完了</span>', html=True
        )
        self.assertNotContains(response, "行政処分情報は未確認")
        self.assertNotContains(response, 'id="finding-tab-6"')
        self.assertNotContains(response, "許認可")

    def test_saved_identity_details_do_not_repeat_in_other_sections(self):
        """入力: 法人番号が複数項目に混ざった保存結果。処理: 結果を表示。期待値: 法人番号は法人実在性だけに表示し、処分の要点を残す。"""
        ExecutionObservation.objects.create(
            run_id="overlapping-result",
            domain="due_diligence",
            model_name="model",
            started_at=timezone.now(),
            completed_at=timezone.now(),
            status="completed",
            registered_tools=[],
            calls=[],
            evidence=[],
            due_diligence_findings=[
                {
                    "topic": "法人実在性",
                    "status": "found",
                    "conclusion": "該当法人を確認。",
                    "corporate_number": "1234567890123",
                    "corporate_url": "https://example.com/",
                },
                {
                    "topic": "行政処分",
                    "status": "found",
                    "conclusion": "処分あり。",
                    "sanction_summary": "法人番号1234567890123と一致。消費者庁が措置命令を行った。",
                    "sanction_url": "https://example.com/order",
                },
                {
                    "topic": "企業公式情報",
                    "status": "found",
                    "conclusion": "法人番号1234567890123で一致。公式サイトの所在地も一致する。消費者庁が措置命令を行った。事業内容は小売業。",
                },
            ],
        )
        self.client.force_login(self.admin)
        response = self.client.get(
            reverse("agt:due_diligence_result", args=["overlapping-result"])
        )
        self.assertEqual(response.content.decode().count("1234567890123"), 1)
        self.assertContains(response, "消費者庁が措置命令を行った。", count=1)
        self.assertContains(response, "事業内容は小売業。")
        self.assertNotContains(response, "所在地も一致")
        self.assertNotContains(response, "出典: gBizINFO（経済産業省）")
        self.assertNotContains(response, "companyNumber=1234567890123")
        self.assertNotContains(response, "https://www.tdb.co.jp/service/u/1000.jsp")
        self.assertContains(
            response,
            "法人番号を確認できなかったため、帝国データバンクの検索リンクを作成できませんでした。",
        )

    def test_historical_failure_and_search_sources_are_distinct(self):
        """入力: 失敗理由のない旧記録と出典。処理: 結果表示。期待値: 未確認と理由不明、出典を表示する。"""
        ExecutionObservation.objects.create(
            run_id="old",
            domain="due_diligence",
            model_name="model",
            started_at=timezone.now(),
            completed_at=timezone.now(),
            status="completed",
            registered_tools=[],
            calls=[{"id": "c1", "name": "corporate_identity", "succeeded": False}],
            evidence=[
                {
                    "kind": "search",
                    "topic": "法人実在性",
                    "url": "https://example.com/path",
                    "host": "example.com",
                    "call_id": "c1",
                }
            ],
        )
        self.client.force_login(self.admin)
        response = self.client.get(reverse("agt:due_diligence_result", args=["old"]))
        self.assertContains(response, "参照を取得・応答未完了")
        self.assertContains(response, "詳細は記録されていません")
        self.assertContains(response, "出典を表示（1件）")
        self.assertContains(response, 'href="https://example.com/path"')


class DueDiligenceIntegrationTest(TransactionTestCase):
    @patch.dict(os.environ, {"OPENAI_API_KEY": ""})
    def test_stream_saves_safe_sources_and_reopens_result(self):
        """入力: 検索結果と危険 URL。処理: 画面から調査して再表示。期待値: 安全な出典だけ保存し再実行しない。"""

        admin = get_user_model().objects.create_superuser(
            username="integration", password="pass"
        )
        self.client.force_login(admin)
        now = datetime.now(utc_timezone.utc)
        payload = {
            "topic": "法人実在性",
            "success": True,
            "sources": [{"url": "https://example.com/path?token=secret"}],
            "citations": [
                {"url": "https://example.com/good"},
                {"url": "https://user:secret@example.com/"},
            ],
        }
        call = ToolCall(
            call_id="c1", name="corporate_identity", arguments={}, sequence=1
        )
        result = ToolResult(
            call_id="c1",
            name=call.name,
            output=json.dumps(payload),
            succeeded=True,
            sequence=1,
        )
        report = Report(
            output=None,
            status=AgentRunStatus.COMPLETED,
            tool_calls=(call,),
            tool_results=(result,),
            turns=1,
        )
        run = AgentRun(
            run_id="integration1",
            input_text="input",
            max_turns=6,
            status=AgentRunStatus.COMPLETED,
            started_at=now,
            completed_at=now,
            tool_calls=(call,),
            tool_results=(result,),
            report=report,
            domain="due_diligence",
            registered_tools=(call.name,),
        )

        received = []

        async def stream(*args, **kwargs):
            received.append(args[1])
            yield {"type": "run.started", "run_id": run.run_id}
            yield {
                "type": "tool.selected",
                "call_id": "c1",
                "tool_name": call.name,
                "sequence": 1,
            }
            yield {"type": "tool.completed", "call_id": "c1", "tool_name": call.name}
            yield {"type": "report.completed", "run_id": run.run_id, "run": run}

        with (
            patch("ai_agent.domain.tools.due_diligence.search.AsyncOpenAI"),
            patch(
                "ai_agent.domain.service.due_diligence.AgentExecutionService.stream",
                stream,
            ),
        ):
            response = self.client.post(
                reverse("agt:due_diligence"),
                {
                    "company": "会社",
                    "purpose": "施工の評判",
                },
            )
            body = b"".join(response.streaming_content).decode()
        self.assertIn("report.completed", body)
        self.assertIn("施工の評判", received[0])
        self.assertNotIn("secret", body)
        record = ExecutionObservation.objects.get(pk=run.run_id)
        self.assertEqual(
            record.investigation_input,
            {
                "company": "会社",
                "location": "",
                "purpose": "施工の評判",
            },
        )
        self.assertNotIn("secret", str(record.evidence))
        page = self.client.get(reverse("agt:due_diligence_result", args=[run.run_id]))
        self.assertContains(page, "https://example.com/good")
        self.assertNotContains(page, "secret")
        self.assertContains(
            self.client.get(reverse("agt:evaluation") + "?domain=due_diligence"),
            "integration1",
        )
