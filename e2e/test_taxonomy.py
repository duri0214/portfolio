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


def check_candidate_permissions(page, context, live_server, data):
    path = live_server.url + "/taxonomy/"
    context.clear_cookies()
    page.goto(path)
    expect(page.get_by_role("button", name="LLM生成候補")).to_be_disabled()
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
    expect(page.get_by_role("button", name="LLM生成候補")).to_be_disabled()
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
    page.get_by_role("link", name="LLM生成候補").click()
    expect(page).to_have_url(live_server.url + "/taxonomy/llm-candidates/")


@pytest.mark.django_db(transaction=True)
def test_taxonomy_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 画面と分類候補の権限別導線を確認する。
    - 期待値: ゲストと一般ユーザーは無効、管理者は候補画面へ移動できる。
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
    ]
    exercise(
        live_server,
        data,
        "taxonomy",
        cases,
        extra_check=lambda page, context, server: check_candidate_permissions(
            page, context, server, data
        ),
        # tests/test_http_methods.py で GET の拒否を確認する。
        django_routes=(
            "/taxonomy/llm-candidates/jobs/1/step/",
            "/taxonomy/llm-candidates/1/approve/",
            "/taxonomy/llm-candidates/1/reject/",
            "txo:llm_candidate_approve_all",
            "txo:llm_candidate_reject_all",
        ),
    )


@pytest.mark.django_db(transaction=True)
def test_create_breed_with_existing_hierarchy(live_server, e2e_data):
    """シナリオ:
    - 入力: 既存の分類階層と新しい品種名。
    - 処理: 階層を選択して品種を登録し、編集・削除する。
    - 期待値: 登録・更新が詳細に反映され、削除後は一覧から消える。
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
                expect(page.locator(f"#id_{name}_name")).to_be_disabled()
            page.locator("#id_breed_name").fill("画面テスト品種")
            page.locator("#id_breed_name_kana").fill("ガメンテスト")
            page.get_by_role("button", name="登録", exact=True).click()
            expect(page.get_by_text("画面テスト品種").first).to_be_visible()
            assert "/taxonomy/breeds/new/" not in page.url
            page.get_by_role("link", name="編集", exact=True).click()
            page.locator("#id_remark").fill("更新した備考")
            page.get_by_role("button", name="更新", exact=True).click()
            expect(page.get_by_text("更新した備考")).to_be_visible()
            page.get_by_role("link", name="一覧へ戻る").click()
            row = page.get_by_role("row").filter(has_text="画面テスト品種")
            row.get_by_role("link", name="削除", exact=True).click()
            expect(page.get_by_role("heading", name="削除確認")).to_be_visible()
            page.get_by_role("button", name="削除", exact=True).click()
            expect(
                page.get_by_role("row").filter(has_text="画面テスト品種")
            ).to_have_count(0)
        finally:
            browser.close()
