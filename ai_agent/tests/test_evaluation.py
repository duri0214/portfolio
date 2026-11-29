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
