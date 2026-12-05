from pathlib import Path
import json

from django.conf import settings
import pytest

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
