from playwright.sync_api import sync_playwright
import pytest

from support import exercise
from taxonomy.models import (
    Kingdom,
    Phylum,
    Classification,
    Family,
    Genus,
    Species,
    Breed,
)


def prepare_app(data, monkeypatch):
    kingdom = Kingdom.objects.create(name="E2E", name_en="E2E")
    phylum = Phylum.objects.create(name="E2E", name_en="E2E", kingdom=kingdom)
    classification = Classification.objects.create(
        name="E2E", name_en="E2E", phylum=phylum
    )
    family = Family.objects.create(
        name="E2E", name_en="E2E", classification=classification
    )
    genus = Genus.objects.create(name="E2E", name_en="E2E", family=family)
    species = Species.objects.create(name="E2E", name_en="E2E", genus=genus)
    breed = Breed.objects.create(name="E2E", name_kana="E2E", species=species)
    return {"breed": breed}


@pytest.mark.django_db(transaction=True)
def test_taxonomy_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/taxonomy/", "page", 200, False),
        ("/taxonomy/breeds/", "page", 200, False),
        ("/taxonomy/breeds/new/", "page", 200, False),
        ("/taxonomy/llm-candidates/", "page", 200, False),
        ("/taxonomy/observation/", "page", 200, False),
        ("/taxonomy/llm-candidates/new/", "page", 200, False),
        ("/taxonomy/kingdom/create/", "page", 200, False),
        ("/taxonomy/phylum/create/", "page", 200, False),
        ("/taxonomy/classification/create/", "page", 200, False),
        ("/taxonomy/family/create/", "page", 200, False),
        ("/taxonomy/genus/create/", "page", 200, False),
        ("/taxonomy/species/create/", "page", 200, False),
        ("/taxonomy/breed/create/", "page", 200, False),
        ("/taxonomy/tag/create/", "page", 200, False),
        (f"/taxonomy/breeds/{data['breed'].pk}/", "page", 200, False),
        (f"/taxonomy/breeds/{data['breed'].pk}/edit/", "page", 200, False),
        (f"/taxonomy/breeds/{data['breed'].pk}/delete/", "page", 200, False),
        ("/taxonomy/llm-candidates/jobs/1/step/", "request", 405, False),
        ("/taxonomy/llm-candidates/1/approve/", "request", 405, False),
        ("/taxonomy/llm-candidates/1/reject/", "request", 405, False),
        ("/taxonomy/llm-candidates/approve-all/", "request", 405, False),
        ("/taxonomy/llm-candidates/reject-all/", "request", 405, False),
    ]
    exercise(live_server, data, "taxonomy", cases)


@pytest.mark.django_db(transaction=True)
def test_removed_breed_tags_url(live_server):
    """シナリオ:
    - 入力: 削除済み URL。
    - 処理: URL を開く。
    - 期待値: 404 が返る。
    """

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        response = browser.new_page().goto(
            live_server.url + "/taxonomy/breed_tag/update/"
        )
        assert response is not None and response.status == 404
        browser.close()
