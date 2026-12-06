from playwright.sync_api import expect, sync_playwright
import pytest

from support import exercise, route_browser_request
from taxonomy.models import (
    Kingdom,
    Phylum,
    Classification,
    Family,
    Genus,
    Species,
    Breed,
)
from taxonomy.domain.service.llm_taxonomy_candidate_generation import (
    LLMTaxonomyCandidateGenerationService,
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
    candidate_data = {
        "kingdom_name": "E2E",
        "kingdom_name_en": "E2E",
        "phylum_name": "E2E",
        "phylum_name_en": "E2E",
        "classification_name": "E2E",
        "classification_name_en": "E2E",
        "family_name": "E2E",
        "family_name_en": "E2E",
        "genus_name": "E2E",
        "genus_name_en": "E2E",
        "species_name": "画面テスト種",
        "species_name_en": "E2E Species",
        "breed_name": "画面テスト候補",
        "breed_name_kana": "ガメンテストコウホ",
    }
    monkeypatch.setattr(
        LLMTaxonomyCandidateGenerationService,
        "_generate_target_names",
        classmethod(lambda cls: ["画面テスト対象"]),
    )
    monkeypatch.setattr(
        LLMTaxonomyCandidateGenerationService,
        "_generate_candidate_detail",
        classmethod(lambda cls, target_name: [candidate_data]),
    )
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
    page.get_by_role("button", name="今回のおすすめ候補を生成").click()
    expect(page.locator("#llm-generation-job-panel")).to_be_visible()
    expect(page.locator("#llm-generation-job-status")).to_have_text(
        "完了", timeout=15000
    )
    expect(
        page.get_by_role("button", name="レビュー待ちのLLM生成候補を開く")
    ).to_be_enabled()
    page.get_by_role("button", name="レビュー待ちのLLM生成候補を開く").click()
    expect(page.get_by_text("画面テスト候補")).to_be_visible()
    page.locator("#id_source_name").fill("画面テスト出典")
    page.locator("#id_source_url").fill("https://example.test/taxon")
    page.locator("#id_llm_note").fill("画面で内容を確認しました")
    page.get_by_role("button", name="承認", exact=True).click()
    expect(page.get_by_role("heading", name="画面テスト候補")).to_be_visible()
    page.goto(live_server.url + "/taxonomy/llm-candidates/")
    candidate_row = page.get_by_role("row").filter(has_text="画面テスト候補")
    expect(candidate_row).to_contain_text("承認済み")


@pytest.mark.django_db(transaction=True)
def test_taxonomy_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 固定応答で候補生成ジョブを完了し、候補の出典情報を編集して承認する。
    - 期待値: ゲストと一般ユーザーは候補操作不可、管理者は生成進捗を確認して品種を承認できる。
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
                "**/*", lambda route: route_browser_request(route, live_server.url)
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
