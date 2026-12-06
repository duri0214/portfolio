from django.utils import timezone
import pytest
from playwright.sync_api import expect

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

    async def stream(self, company, location, purpose, corporate_number=""):
        yield {"type": "run.started", "run_id": "e2e"}
        yield {"type": "report.completed", "run_id": "e2e", "status": "completed"}

    monkeypatch.setattr(
        "ai_agent.due_diligence_views.DueDiligenceService.stream", stream
    )
    return {}


def check_investigation_permissions(page, context, live_server, data):
    path = live_server.url + "/ai_agent/due-diligence/"
    context.clear_cookies()
    page.goto(path)
    expect(page.get_by_role("button", name="調査を開始")).to_be_disabled()
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.reload()
    expect(page.get_by_role("button", name="調査を開始")).to_be_disabled()
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["admin_session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.reload()
    expect(page.get_by_role("button", name="調査を開始")).to_be_enabled()
    page.locator("#id_company").fill("E2E")
    page.locator("#id_purpose").fill("画面テストの確認")
    page.get_by_role("button", name="調査を開始").click()
    expect(page.get_by_role("heading", name="調査結果")).to_be_visible()
    expect(page.get_by_text("実行 ID: e2e")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_ai_agent_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 調査画面を権限別に開き、管理者として固定イベントの調査を開始する。
    - 期待値: ゲストと一般ユーザーは実行不可、管理者は完了結果へ遷移する。
    """
    data = e2e_data
    cases = [
        ("/ai_agent/", "page", 200, False),
        ("/ai_agent/due-diligence/", "page", 200, False),
        ("/ai_agent/evaluation/", "page", 200, True),
        ("/ai_agent/due-diligence/e2e/", "page", 200, True),
    ]
    exercise(
        live_server,
        data,
        "ai_agent",
        cases,
        extra_check=lambda page, context, server: check_investigation_permissions(
            page, context, server, data
        ),
        django_routes=(
            "/ai_agent/due-diligence/example/retry/",
            "/ai_agent/due-diligence/e2e-missing/candidates/",
        ),
    )
