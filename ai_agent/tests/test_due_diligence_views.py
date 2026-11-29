import json
from datetime import datetime, timezone as utc_timezone
from unittest.mock import patch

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
from ai_agent.templatetags.due_diligence_markdown import due_diligence_markdown


class DueDiligenceViewTest(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username="investigation-admin", password="pass"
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
                    "text": "**法人番号 1234567890123**\n\n| 項目 | 結果 |\n|---|---|\n| 法人 | 会社 |\n\n<script>alert(1)</script>",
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
        self.assertContains(
            response, "<strong>法人番号 1234567890123</strong>", html=True
        )
        self.assertContains(response, "<table>")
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
                {"topic": "法人実在性", "text": "保存された調査結果"}
            ],
        )
        migrate_investigation_domain(apps, SimpleNamespace(connection=connection))
        record.refresh_from_db()
        self.assertEqual(record.domain, "due_diligence")
        self.assertEqual(record.due_diligence_findings[0]["text"], "保存された調査結果")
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

    def test_markdown_disables_untrusted_html_and_links(self):
        """入力: 外部 HTML と危険なリンク。処理: Markdown 描画。期待値: 実行可能な要素を作らない。"""
        rendered = due_diligence_markdown(
            "**太字** <img src=x onerror=alert(1)> [link](javascript:alert(1)) ![x](https://example.com/x)"
        )
        self.assertIn("<strong>太字</strong>", rendered)
        self.assertNotIn("<img", rendered)
        self.assertNotIn("<a ", rendered)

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

        async def stream(*args, **kwargs):
            yield {"type": "run.started", "run_id": run.run_id}
            yield {
                "type": "tool.selected",
                "call_id": "c1",
                "tool_name": call.name,
                "sequence": 1,
            }
            yield {"type": "tool.completed", "call_id": "c1", "tool_name": call.name}
            yield {"type": "report.completed", "run_id": run.run_id, "run": run}

        with patch(
            "ai_agent.domain.service.due_diligence.AgentExecutionService.stream", stream
        ):
            response = self.client.post(
                reverse("agt:due_diligence"),
                {"company": "会社", "location": "東京", "purpose": "取引"},
            )
            body = b"".join(response.streaming_content).decode()
        self.assertIn("report.completed", body)
        self.assertNotIn("secret", body)
        record = ExecutionObservation.objects.get(pk=run.run_id)
        self.assertNotIn("secret", str(record.evidence))
        page = self.client.get(reverse("agt:due_diligence_result", args=[run.run_id]))
        self.assertContains(page, "https://example.com/good")
        self.assertNotContains(page, "secret")
        self.assertContains(
            self.client.get(reverse("agt:evaluation") + "?domain=due_diligence"),
            "integration1",
        )
