from datetime import date

from django.utils import timezone
import pytest
from playwright.sync_api import expect

from kokkai.models import (
    ReadingSupportEntry,
    Meeting,
    ObservedPerson,
    MeetingScenario,
    ScenarioActor,
    ScenarioPlay,
    ScenarioTurn,
    Speech,
)
from support import exercise


def prepare_app(data, monkeypatch):
    entry = ReadingSupportEntry.objects.create(
        word="E2E", reading="E2E", description="E2E"
    )
    meeting = Meeting.objects.create(
        meeting_date=date(2025, 1, 1),
        session_number=1,
        house="E2E",
        committee="E2E",
        meeting_number="1",
        min_id="E2E",
        url="https://example.test/",
    )
    person = ObservedPerson.objects.create(name="E2E")
    scenario = MeetingScenario.objects.create(
        meeting=meeting,
        version=1,
        source_hash="e2e",
        prompt_version="e2e",
        generator_model="e2e",
        title="E2E",
        overview="E2E",
        success_label="E2E",
        failure_label="E2E",
        judgment_criteria="E2E",
    )
    actor = ScenarioActor.objects.create(scenario=scenario, display_order=1, name="E2E")
    play = ScenarioPlay.objects.create(
        scenario=scenario, selected_actor=actor, completed_at=timezone.now()
    )
    other_actor = ScenarioActor.objects.create(
        scenario=scenario, display_order=2, name="Other"
    )
    speech = Speech.objects.create(
        meeting=meeting, speaker_name="Other", speech_text="E2E", speech_order=1
    )
    ScenarioTurn.objects.create(
        scenario=scenario,
        turn_number=1,
        actor=other_actor,
        dialogue="E2E",
        evidence_speech=speech,
        evidence_note="E2E",
    )
    active_play = ScenarioPlay.objects.create(scenario=scenario, selected_actor=actor)
    return {
        "active_play": active_play,
        "entry": entry,
        "meeting": meeting,
        "person": person,
        "play": play,
        "scenario": scenario,
    }


def check_reading_support_access(page, context, live_server, data):
    path = live_server.url + "/kokkai/"
    context.clear_cookies()
    page.goto(path)
    expect(page.get_by_role("button", name="読み仮名支援辞書")).to_be_disabled()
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
    expect(page.get_by_role("button", name="読み仮名支援辞書")).to_be_disabled()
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
    page.get_by_role("link", name="読み仮名支援辞書").click()
    assert "/kokkai/reading-support/" in page.url


@pytest.mark.django_db(transaction=True)
def test_kokkai_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開き、権限ごとの辞書管理導線を確認する。
    - 期待値: ゲストと一般ユーザーでは無効、管理者は辞書画面へ移動できる。
    """
    data = e2e_data
    cases = [
        ("/kokkai/", "page", 200, False),
        ("/kokkai/traceability/", "page", 200, False),
        (f"/kokkai/scenario/play/{data['active_play'].play_id}/", "page", 200, False),
        (f"/kokkai/scenario/play/{data['play'].play_id}/result/", "page", 200, False),
        (f"/kokkai/meeting/{data['meeting'].pk}/", "page", 200, False),
        (f"/kokkai/politicians/{data['person'].pk}/", "page", 200, False),
        (f"/kokkai/scenario/{data['scenario'].pk}/actors/", "page", 200, False),
        (
            f"/kokkai/reading-support/entries/{data['entry'].pk}/edit/",
            "page",
            200,
            True,
        ),
        ("/kokkai/reading-support/", "page", 200, True),
        ("/kokkai/reading-support/csv-import/", "page", 200, True),
    ]
    exercise(
        live_server,
        data,
        "kokkai",
        cases,
        extra_check=lambda page, context, server: check_reading_support_access(
            page, context, server, data
        ),
        django_routes=(
            "/kokkai/traceability/imports/00000000-0000-0000-0000-000000000000/step/",
            "/kokkai/reading-support/entries/1/delete/",
            "kokkai:reading_support_csv_template",
        ),
    )
