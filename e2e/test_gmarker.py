import pytest

from gmarker.domain.service.place_candidate_filter import PlaceCandidateFilter
from gmarker.models import NearbyPlace, Place
from support import exercise


def prepare_app(data, monkeypatch):
    NearbyPlace.objects.create(
        category=9,
        place=Place.objects.create(place_id="e2e", name="E2E", location="35,139"),
    )
    monkeypatch.setenv("GOOGLE_MAPS_BE_API_KEY", "e2e-only")
    monkeypatch.setattr(
        PlaceCandidateFilter,
        "collect",
        lambda *args, **kwargs: {
            "criteria_slug": "shibuya-craft-beer",
            "label": "E2E",
            "counts": {"candidates": 0, "manual_review": 0, "excluded": 0},
            "candidates": [],
        },
    )
    return {}


@pytest.mark.django_db(transaction=True)
def test_gmarker_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/gmarker/", "page", 200, False),
        ("/gmarker/search/9", "page", 200, False),
        ("/gmarker/candidates/shibuya-craft-beer/", "page", 200, False),
        ("/gmarker/coord/create/", "page", 200, False),
        ("/gmarker/candidates/e2e-nonexistent/", "request", 404, False),
    ]
    exercise(live_server, data, "gmarker", cases)
