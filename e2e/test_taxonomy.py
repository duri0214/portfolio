from playwright.sync_api import expect, sync_playwright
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


@pytest.mark.django_db(transaction=True)
def test_create_breed_with_existing_hierarchy(live_server, e2e_data):
    """シナリオ:
    - 入力: 既存の分類階層と新しい品種名。
    - 処理: 階層を順に選択して品種を登録する。
    - 期待値: 登録した品種の詳細画面が表示される。
    """
    species = e2e_data["breed"].species
    genus = species.genus
    family = genus.family
    classification = family.classification
    phylum = classification.phylum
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
            page.goto(live_server.url + "/taxonomy/breeds/new/")
            for name, value in (
                ("kingdom", phylum.kingdom_id),
                ("phylum", phylum.pk),
                ("classification", classification.pk),
                ("family", family.pk),
                ("genus", genus.pk),
                ("species", species.pk),
            ):
                page.locator(f"#id_{name}").select_option(str(value))
            page.locator("#id_breed_name").fill("画面テスト品種")
            page.locator("#id_breed_name_kana").fill("ガメンテスト")
            page.get_by_role("button", name="登録", exact=True).click()
            expect(page.get_by_text("画面テスト品種").first).to_be_visible()
            assert "/taxonomy/breeds/new/" not in page.url
        finally:
            browser.close()
