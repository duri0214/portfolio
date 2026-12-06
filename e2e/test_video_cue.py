from pathlib import Path
import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
import pytest
from playwright.sync_api import expect, sync_playwright

from support import exercise, route_browser_request


def prepare_app(data, monkeypatch):
    result_dir = Path(settings.MEDIA_ROOT) / "video_cue" / "e2e"
    result_dir.mkdir(parents=True, exist_ok=True)
    (result_dir / "analysis.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "input": {"path": "source.mp4", "duration_seconds": 14},
                "highlight_path": "highlights.mp4",
                "events": [
                    {
                        "start_seconds": 1.8,
                        "end_seconds": 4,
                        "peak_change_ratio": 0.05,
                        "clip_path": "events/event-001.mp4",
                        "highlight_start_seconds": 1,
                    },
                    {
                        "start_seconds": 5,
                        "end_seconds": 5.5,
                        "peak_change_ratio": 0.04,
                        "clip_path": "events/event-002.mp4",
                        "highlight_start_seconds": 3.3,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    (result_dir / "highlights.mp4").write_bytes(
        (Path(__file__).parent / "fixtures" / "highlight.mp4").read_bytes()
    )
    return {}


def check_playback(page, context, live_server):
    page.goto(live_server.url + "/video_cue/e2e/")
    video = page.locator("#cue-video")
    page.wait_for_function("document.querySelector('#cue-video').readyState >= 1")
    page.locator(".event-button").first.click()
    page.wait_for_function("document.querySelector('#cue-video').currentTime >= 0.9")
    expect(page.locator(".event-button").first).to_have_attribute(
        "aria-current", "true"
    )
    expect(video).to_have_attribute("src", "/video_cue/e2e/media/highlight/")
    page.locator("#toggle-play").click()
    page.wait_for_function("!document.querySelector('#cue-video').paused")
    page.locator("#toggle-play").click()
    page.wait_for_function("document.querySelector('#cue-video').paused")
    page.get_by_label("再生速度").select_option("1.5")
    assert video.evaluate("element => element.playbackRate") == 1.5
    page.locator("#seek").fill("2")
    page.wait_for_function("document.querySelector('#cue-video').currentTime >= 1.9")
    page.get_by_role("button", name="イベント 1 へ移動").click()
    page.wait_for_function("document.querySelector('#cue-video').currentTime < 1.2")
    page.locator("#next-event").click()
    page.wait_for_function("document.querySelector('#cue-video').currentTime >= 3.2")
    expect(page.locator(".event-button").nth(1)).to_have_attribute(
        "aria-current", "true"
    )
    page.locator("#previous-event").click()
    page.wait_for_function("document.querySelector('#cue-video').currentTime < 1.2")
    expect(page.locator(".event-button").first).to_have_attribute(
        "aria-current", "true"
    )


@pytest.mark.django_db(transaction=True)
def test_video_cue_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: イベント選択、再生・停止、速度・位置変更、前後の移動を行う。
    - 期待値: 動画の再生状態・速度・位置と選択中イベントが操作に従う。
    """
    data = e2e_data
    cases = [
        ("/video_cue/", "page", 200, False),
        ("/video_cue/e2e/", "page", 200, False),
    ]
    exercise(
        live_server,
        data,
        "video_cue",
        cases,
        extra_check=check_playback,
        # video_cue/tests.py の upload、直接配信拒否、動画配信を参照。
        django_routes=(
            "/video_cue/api/results/example/",
            "/media/video_cue/e2e/analysis.json",
            "/video_cue/e2e/media/highlight/",
        ),
    )


@pytest.mark.django_db(transaction=True)
def test_video_access_by_role(live_server, e2e_data):
    """シナリオ:
    - 入力: ゲスト、一般ユーザー、スタッフ。
    - 処理: 録画一覧を開く。
    - 期待値: スタッフだけが一覧を閲覧できる。
    """
    user = get_user_model().objects.create_user("viewer", password="test")
    session = SessionStore()
    session["_auth_user_id"] = str(user.pk)
    session["_auth_user_backend"] = "django.contrib.auth.backends.ModelBackend"
    session["_auth_user_hash"] = user.get_session_auth_hash()
    session.save()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.route(
                "**/*", lambda route: route_browser_request(route, live_server.url)
            )
            response = page.goto(live_server.url + "/video_cue/")
            assert response.status == 403
            expect(page.get_by_role("button", name="録画を開く")).to_be_disabled()
            page.context.add_cookies(
                [
                    {
                        "name": "sessionid",
                        "value": session.session_key,
                        "url": live_server.url,
                    }
                ]
            )
            response = page.reload()
            assert response.status == 403
            expect(
                page.get_by_text("録画の閲覧にはスタッフ権限が必要です")
            ).to_be_visible()
            page.context.add_cookies(
                [
                    {
                        "name": "sessionid",
                        "value": e2e_data["session"].session_key,
                        "url": live_server.url,
                    }
                ]
            )
            response = page.reload()
            assert response.status == 200
            expect(page.get_by_role("heading", name="録画一覧")).to_be_visible()
            page.context.add_cookies(
                [
                    {
                        "name": "sessionid",
                        "value": e2e_data["admin_session"].session_key,
                        "url": live_server.url,
                    }
                ]
            )
            response = page.reload()
            assert response.status == 200
            expect(page.get_by_role("heading", name="録画一覧")).to_be_visible()
        finally:
            browser.close()
