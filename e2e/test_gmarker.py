import pytest
from playwright.sync_api import expect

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
            "counts": {"candidates": 1, "manual_review": 0, "excluded": 0},
            "candidates": [
                {
                    "place_id": "e2e-candidate",
                    "name": "画面テスト候補店",
                    "formatted_address": "東京都渋谷区",
                    "location": {"lat": 35.66, "lng": 139.7},
                    "rating": 4.5,
                    "google_maps_uri": "https://maps.example.test/e2e-candidate",
                    "reviews": [
                        {
                            "author": "E2E",
                            "review_text": "候補店のレビューです",
                            "publish_time": "2026-01-01",
                        }
                    ],
                }
            ],
        },
    )
    return {}


def check_candidate_search(page, context, live_server):
    page.goto(live_server.url + "/gmarker/")
    page.locator(
        "form[action='/gmarker/candidates/shibuya-craft-beer/'] button"
    ).click()
    expect(page.get_by_role("status")).to_contain_text("1 件を表示しています")
    expect(page.get_by_role("heading", name="画面テスト候補店")).to_be_visible()
    expect(page.get_by_text("候補店のレビューです")).to_be_visible()


def check_coordinate_registration(page, context, live_server):
    page.goto(live_server.url + "/gmarker/coord/create/")
    page.locator("#id_latitude").fill("35.1234")
    page.locator("#id_longitude").fill("139.5678")
    page.get_by_role("button", name="登録する").click()
    page.goto(live_server.url + "/gmarker/coord/create/")
    expect(page.locator("#id_latitude")).to_have_value("35.1234")
    expect(page.locator("#id_longitude")).to_have_value("139.5678")


def check_gmarker_workflows(page, context, live_server):
    check_candidate_search(page, context, live_server)
    check_coordinate_registration(page, context, live_server)


@pytest.mark.django_db(transaction=True)
def test_gmarker_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 画面を開き、中心座標を登録して再表示する。
    - 期待値: 登録した緯度・経度が入力欄に表示される。
    """
    data = e2e_data
    cases = [
        ("/gmarker/", "page", 200, False),
        ("/gmarker/search/9", "page", 200, False),
        ("/gmarker/candidates/shibuya-craft-beer/", "page", 200, False),
        ("/gmarker/coord/create/", "page", 200, False),
    ]
    exercise(
        live_server,
        data,
        "gmarker",
        cases,
        extra_check=check_gmarker_workflows,
    )
