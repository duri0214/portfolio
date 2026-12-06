from datetime import date
import re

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
    player_speech = Speech.objects.create(
        meeting=meeting, speaker_name="E2E", speech_text="選択する会話", speech_order=2
    )
    ScenarioTurn.objects.create(
        scenario=scenario,
        turn_number=2,
        actor=actor,
        dialogue="選択する会話",
        evidence_speech=player_speech,
        evidence_note="回答の根拠 E2E",
    )
    active_play = ScenarioPlay.objects.create(scenario=scenario, selected_actor=actor)
    monkeypatch.setattr(
        "kokkai.views.MeetingCatalogService.rebuild_meeting_catalog",
        lambda self, start_date, end_date: 1,
    )
    monkeypatch.setattr(
        "kokkai.views.KokkaiPipeline.import_selected_meetings",
        lambda self, meeting_ids: 1,
    )

    class FixedScenarioGenerator:
        def generate_choices(self, *args, **kwargs):
            return {
                "choices": [
                    {
                        "text": "根拠を確認して説明する。",
                        "is_correct": True,
                        "rationale": "記録に沿って説明するため。",
                    },
                    {
                        "text": "記録を確認せずに答える。",
                        "is_correct": False,
                        "rationale": "根拠が不足しているため。",
                    },
                ]
            }

    monkeypatch.setattr(
        "kokkai.domain.service.scenario_play.OpenAIScenarioGenerator",
        FixedScenarioGenerator,
    )
    return {
        "active_play": active_play,
        "actor": actor,
        "entry": entry,
        "meeting": meeting,
        "person": person,
        "play": play,
        "scenario": scenario,
    }


def check_scenario_play(page, context, live_server, data):
    page.goto(live_server.url + f"/kokkai/scenario/{data['scenario'].pk}/actors/")
    page.locator(f"input[name='actor_id'][value='{data['actor'].pk}']").check()
    page.get_by_role("button", name="この役割で開始").click()
    expect(page.get_by_text("Other", exact=True)).to_be_visible()
    page.get_by_role("button", name="次の展開へ").click()
    expect(page.get_by_text("あなたなら、どう返す？")).to_be_visible()
    expect(page.locator("[data-choice-card]")).to_have_count(2)
    page.locator("[data-choice-card]").first.click()
    expect(page).to_have_url(re.compile(r"/kokkai/scenario/play/.+/result/"))
    expect(page.get_by_text("根拠に沿った選択")).to_be_visible()


def check_meeting_search(page, context, live_server):
    page.goto(live_server.url + "/kokkai/")
    page.locator("#start_date").fill("2025-01-01")
    page.locator("#end_date").fill("2025-01-02")
    page.get_by_role("button", name="会議録を検索").click()
    meeting_row = page.get_by_role("row").filter(has_text="E2E")
    expect(meeting_row).to_be_visible()
    meeting_row.locator("input[name='meeting_ids']").check()
    page.get_by_role("button", name="本文をデータベースに取り込む").click()
    expect(page.get_by_role("alert")).to_contain_text(
        "1件の会議録本文をデータベースに取り込みました"
    )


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
    check_meeting_search(page, context, live_server)
    check_scenario_play(page, context, live_server, data)


@pytest.mark.django_db(transaction=True)
def test_kokkai_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 固定結果の会議録検索・本文取込、権限別の辞書導線とシナリオを操作する。
    - 期待値: 選択した会議録の取込完了が表示され、管理画面は管理者に限られ、回答結果まで遷移する。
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
