from django.utils import timezone
import pytest

from ai_agent.models import ExecutionObservation
from support import exercise


def prepare_app(data, monkeypatch):
    ExecutionObservation.objects.create(
        run_id="e2e",
        domain="due_diligence",
        model_name="e2e",
        started_at=timezone.now(),
        status="completed",
        registered_tools=[],
        calls=[],
        investigation_input={"company": "E2E"},
    )
    return {}


@pytest.mark.django_db(transaction=True)
def test_ai_agent_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/ai_agent/", "page", 200, False),
        ("/ai_agent/due-diligence/", "page", 200, False),
        ("/ai_agent/due-diligence/example/retry/", "request", 405, False),
        ("/ai_agent/due-diligence/e2e-missing/", "request", 404, True),
        ("/ai_agent/due-diligence/e2e-missing/candidates/", "request", 404, True),
        ("/ai_agent/evaluation/", "page", 200, True),
        ("/ai_agent/due-diligence/e2e/", "page", 200, True),
    ]
    exercise(live_server, data, "ai_agent", cases)
