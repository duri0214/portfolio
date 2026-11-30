from datetime import datetime, timezone
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from ai_agent.domain.repository.observations import ObservationRepository
from ai_agent.domain.valueobject.agent_execution import AgentRunStatus
from ai_agent.models import ExecutionObservation


class EvaluationTest(TestCase):
    """評価記録と管理者向け画面を検証する。"""

    def test_save_is_idempotent_and_does_not_store_arguments(self):
        """入力: 同じ実行を二度保存。処理: 記録。期待値: 1件のみで引数を保存しない。"""
        now = datetime.now(timezone.utc)
        call = SimpleNamespace(
            call_id="c1", name="a", sequence=1, arguments={"secret": "x"}
        )
        run = SimpleNamespace(
            run_id="r1",
            started_at=now,
            completed_at=now,
            status=AgentRunStatus.COMPLETED,
            tool_calls=[call],
            tool_results=[],
        )
        for _ in range(2):
            ObservationRepository.save_game(run, "model", ["a", "b"], ["a"])
        self.assertEqual(ExecutionObservation.objects.count(), 1)
        self.assertEqual(
            ExecutionObservation.objects.get().calls,
            [{"id": "c1", "name": "a", "sequence": 1, "succeeded": None}],
        )

    def test_evaluation_requires_superuser(self):
        """入力: 一般ユーザーと管理者。処理: 画面を開く。期待値: 管理者だけ閲覧できる。"""
        user = get_user_model().objects.create_user(username="user", password="x")
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("agt:evaluation")).status_code, 403)
        user.is_superuser = True
        user.save()
        self.assertEqual(self.client.get(reverse("agt:evaluation")).status_code, 200)

    def test_interrupted_stream_retains_events_and_deduplicates(self):
        """入力: 重複イベントと中断。処理: 記録。期待値: 呼出1件と未観測結果が残る。"""
        ObservationRepository.start("run-stream", "game", "model", ["a"], ["a"])
        event = {
            "type": "tool.selected",
            "call_id": "call",
            "tool_name": "a",
            "sequence": 1,
        }
        ObservationRepository.event("run-stream", event)
        ObservationRepository.event("run-stream", event)
        ObservationRepository.interrupt("run-stream")
        record = ExecutionObservation.objects.get(pk="run-stream")
        self.assertEqual(record.status, "interrupted")
        self.assertEqual(len(record.calls), 1)
        self.assertIsNone(record.calls[0]["succeeded"])

    def test_dd_sources_can_be_traced_to_run(self):
        """入力: 取引先調査の検索参照と引用。処理: 保存・画面表示。期待値: URLと実行に辿れる。"""
        now = datetime.now(timezone.utc)
        run = SimpleNamespace(
            run_id="dd-1",
            started_at=now,
            completed_at=now,
            status=AgentRunStatus.COMPLETED,
            tool_calls=[],
            tool_results=[],
            usage=None,
        )
        ObservationRepository.finish(
            run,
            "due_diligence",
            "model",
            ["search"],
            evidence=[
                {
                    "kind": "search",
                    "url": "https://www.example.co.jp/search",
                    "topic": "法人",
                    "call_id": "c",
                },
                {
                    "kind": "citation",
                    "url": "https://www.example.co.jp/source",
                    "topic": "法人",
                    "call_id": "c",
                },
                {"kind": "unconfirmed", "topic": "行政処分"},
            ],
        )
        admin = get_user_model().objects.create_superuser(
            username="admin", password="x"
        )
        self.client.force_login(admin)
        response = self.client.get(
            reverse("agt:evaluation"), {"domain": "due_diligence"}
        )
        self.assertContains(response, "example.co.jp")
        self.assertContains(response, "https://www.example.co.jp/source")
        self.assertContains(response, 'href="#run-dd-1"')
        self.assertContains(response, "1 / 2 件")

    def test_dd_source_rejects_unsafe_url(self):
        """入力: スクリプトURL。処理: 出典検証。期待値: 保存前に拒否する。"""
        with self.assertRaises(ValueError):
            ObservationRepository._evidence(
                [{"kind": "citation", "url": "javascript:alert(1)"}]
            )

    def test_query_values_are_never_stored_or_displayed(self):
        """名前に関係なくクエリ値を保存せず、参照不能なURLを明示する。"""
        now = datetime.now(timezone.utc)
        run = SimpleNamespace(
            run_id="dd-query",
            started_at=now,
            completed_at=now,
            status=AgentRunStatus.COMPLETED,
            tool_calls=[],
            tool_results=[],
        )
        ObservationRepository.finish(
            run,
            "due_diligence",
            "model",
            ["search"],
            evidence=[
                {
                    "kind": "search",
                    "url": "https://example.com/a?ordinary=secretvalue",
                    "topic": "法人",
                },
                {
                    "kind": "citation",
                    "url": "https://example.com/b#fragmentsecret",
                    "topic": "法人",
                },
                {"kind": "unconfirmed", "topic": "行政処分"},
            ],
        )
        record = ExecutionObservation.objects.get(pk="dd-query")
        self.assertIsNone(record.evidence[0]["url"])
        self.assertEqual(record.evidence[1]["url"], "https://example.com/b")
        self.assertNotIn("secretvalue", str(record.evidence))
        admin = get_user_model().objects.create_superuser(
            username="query-admin", password="x"
        )
        self.client.force_login(admin)
        response = self.client.get(
            reverse("agt:evaluation"), {"domain": "due_diligence"}
        )
        self.assertContains(response, "URLは安全性を確認できないため利用不可")
        self.assertContains(response, 'href="#run-dd-query"')
        self.assertNotContains(response, "secretvalue")
        self.assertNotContains(response, "fragmentsecret")

    def test_public_corporate_number_link_is_preserved(self):
        """入力: 法人番号と追跡クエリ。処理: 出典保存。期待値: 法人番号を保持し追跡情報を除く。"""
        item = ObservationRepository._evidence(
            [
                {
                    "kind": "citation",
                    "url": "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1234567890123&utm_source=other",
                    "topic": "法人",
                }
            ]
        )[0]
        self.assertEqual(
            item["url"],
            "https://info.gbiz.go.jp/hojin/ichiran?hojinBango=1234567890123",
        )

    def test_invalid_dates_are_rejected(self):
        """入力: 無効な日付や逆転した期間。処理: 評価画面を表示。期待値: 400を返す。"""
        admin = get_user_model().objects.create_superuser(
            username="admin-date", password="x"
        )
        self.client.force_login(admin)
        url = reverse("agt:evaluation")
        self.assertEqual(self.client.get(url, {"start": "2026-02-30"}).status_code, 400)
        self.assertEqual(
            self.client.get(
                url, {"start": "2026-03-01", "end": "2026-02-01"}
            ).status_code,
            400,
        )
