from pathlib import Path
import json

from django.conf import settings
import pytest
from playwright.sync_api import expect, sync_playwright

from support import exercise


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
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (result_dir / "highlights.mp4").write_bytes(b"e2e-video")
    return {}


def check_video(page, context, live_server):
    response = context.request.get(live_server.url + "/video_cue/e2e/media/highlight/")
    assert response.status == 200
    assert response.body() == b"e2e-video"


@pytest.mark.django_db(transaction=True)
def test_video_cue_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/video_cue/", "page", 200, False),
        ("/video_cue/e2e/", "page", 200, False),
        ("/video_cue/api/results/example/", "request", 405, False),
        ("/media/video_cue/e2e/analysis.json", "request", 404, False),
        ("/video_cue/e2e/media/highlight/", "request", 200, False),
    ]
    exercise(live_server, data, "video_cue", cases, extra_check=check_video)


@pytest.mark.django_db(transaction=True)
def test_video_access_by_role(live_server, e2e_data):
    """シナリオ:
    - 入力: ゲスト、一般ユーザー、スタッフ。
    - 処理: 録画一覧を開く。
    - 期待値: スタッフだけが一覧を閲覧できる。
    """
    user = e2e_data["user"]
    user.is_staff = False
    user.save(update_fields=["is_staff"])
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(live_server.url + "/")
                    else route.abort()
                ),
            )
            response = page.goto(live_server.url + "/video_cue/")
            assert response.status == 403
            expect(page.get_by_role("button", name="録画を開く")).to_be_disabled()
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
            assert response.status == 403
            expect(
                page.get_by_text("録画の閲覧にはスタッフ権限が必要です")
            ).to_be_visible()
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
