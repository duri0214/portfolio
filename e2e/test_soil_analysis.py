from datetime import date
from types import SimpleNamespace

import pytest
from playwright.sync_api import expect

from soil_analysis.domain.service.municipality_soil_map import (
    MunicipalitySoilMapService,
)
from soil_analysis.models import (
    Company,
    CompanyCategory,
    LandReviewTemplate,
    JmaArea,
    JmaPrefecture,
    JmaRegion,
    JmaCity,
    CultivationType,
    Land,
    Crop,
    LandPeriod,
    SamplingMethod,
    LandLedger,
)
from support import exercise


def prepare_app(data, monkeypatch):
    user = data["user"]
    session = data["session"]
    category = CompanyCategory.objects.create(name="\u8fb2\u696d\u6cd5\u4eba")
    company = Company.objects.create(name="E2E", category=category)
    review_template = LandReviewTemplate.objects.create(name="E2E", comment="E2E")
    area = JmaArea.objects.create(code="01", name="E2E")
    prefecture = JmaPrefecture.objects.create(code="02", name="E2E", jma_area=area)
    region = JmaRegion.objects.create(code="03", name="E2E", jma_prefecture=prefecture)
    city = JmaCity.objects.create(code="04", name="E2E", jma_region=region)
    cultivation = CultivationType.objects.create(name="E2E")
    land = Land.objects.create(
        name="E2E",
        jma_city=city,
        center="35,139",
        company=company,
        cultivation_type=cultivation,
        owner=user,
    )
    institution_category = CompanyCategory.objects.create(
        name="\u5206\u6790\u6a5f\u95a2"
    )
    institution = Company.objects.create(name="E2E", category=institution_category)
    crop = Crop.objects.create(name="E2E")
    period = LandPeriod.objects.create(name="E2E", year=2025)
    sampling = SamplingMethod.objects.create(name="E2E", times=1)
    land_ledger = LandLedger.objects.create(
        sampling_date=date(2025, 1, 1),
        analytical_agency=institution,
        crop=crop,
        land=land,
        land_period=period,
        sampling_method=sampling,
        sampling_staff=user,
    )
    monkeypatch.setattr(
        MunicipalitySoilMapService,
        "build_municipality_context",
        lambda code: {
            "municipality": SimpleNamespace(name="E2E"),
            "prefecture_id": prefecture.pk,
            "aggregation": None,
            "soil_dataset": SimpleNamespace(),
            "boundary_dataset": SimpleNamespace(),
            "boundary_source_url": "",
        },
    )
    session["chemical_import_session"] = {
        "rows": [
            {
                "row_data": {"land_name": "E2E", "row_number": 1},
                "selected_ledger_id": None,
                "status": "pending",
            }
        ],
        "total_rows": 1,
    }
    session.save()
    return {
        "company": company,
        "institution": institution,
        "land": land,
        "land_ledger": land_ledger,
        "prefecture": prefecture,
        "review_template": review_template,
    }


def check_map_permissions(page, context, live_server, data):
    path = live_server.url + "/soil_analysis/"
    context.clear_cookies()
    page.goto(path)
    expect(page.get_by_role("button", name="地図データを管理")).to_be_disabled()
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
    expect(page.get_by_role("button", name="地図データを管理")).to_be_disabled()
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
    page.get_by_role("link", name="地図データを管理").click()
    assert "/soil_analysis/soil-map/upload" in page.url


def check_review_templates(page, context, live_server, data):
    page.goto(live_server.url + "/soil_analysis/review-templates/")
    page.get_by_role("link", name="定型コメントを追加").click()
    page.locator("#id_name").fill("画面テスト定型文")
    page.locator("#id_comment").fill("登録したコメント")
    page.get_by_role("button", name="追加する").click()
    row = page.get_by_role("row").filter(has_text="画面テスト定型文")
    expect(row).to_contain_text("登録したコメント")
    row.get_by_role("link", name="編集").click()
    page.locator("#id_comment").fill("更新したコメント")
    page.get_by_role("button", name="保存する").click()
    row = page.get_by_role("row").filter(has_text="画面テスト定型文")
    expect(row).to_contain_text("更新したコメント")
    row.get_by_role("link", name="削除").click()
    page.get_by_role("button", name="削除する").click()
    expect(page.get_by_role("row").filter(has_text="画面テスト定型文")).to_have_count(0)


def check_soil_workflows(page, context, live_server, data):
    check_map_permissions(page, context, live_server, data)
    check_review_templates(page, context, live_server, data)


@pytest.mark.django_db(transaction=True)
def test_soil_analysis_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 地図管理の権限別導線と定型コメントの登録・編集・削除を操作する。
    - 期待値: 権限に応じた導線が表示され、定型コメントが作成・更新・削除される。
    """
    data = e2e_data
    cases = [
        ("/soil_analysis/soil-map/municipality/01234", "page", 200, False),
        ("/soil_analysis/chemical/association/field_row/0", "page", 200, False),
        ("/soil_analysis/", "page", 200, False),
        ("/soil_analysis/analysis-institutions/", "page", 200, False),
        ("/soil_analysis/analysis-institutions/create/", "page", 200, False),
        ("/soil_analysis/company-fields/", "page", 200, False),
        ("/soil_analysis/review-templates/", "page", 200, False),
        ("/soil_analysis/review-templates/create/", "page", 200, False),
        ("/soil_analysis/company/create", "page", 200, False),
        ("/soil_analysis/chemical/upload", "page", 200, False),
        ("/soil_analysis/hardness/upload", "page", 200, False),
        ("/soil_analysis/route_suggest/upload", "page", 200, False),
        ("/soil_analysis/farmland-risk", "page", 200, False),
        ("/soil_analysis/chemical/association", "page", 200, False),
        ("/soil_analysis/hardness/association", "page", 200, False),
        ("/soil_analysis/hardness/association/field_group/1", "page", 200, False),
        ("/soil_analysis/route_suggest/ordering", "page", 200, False),
        ("/soil_analysis/picture/land/associate", "page", 200, False),
        ("/soil_analysis/picture/land/associate/result", "page", 200, False),
        ("/soil_analysis/chemical/success", "page", 200, False),
        ("/soil_analysis/chemical/association/success", "page", 200, False),
        ("/soil_analysis/hardness/success", "page", 200, False),
        ("/soil_analysis/hardness/association/success", "page", 200, False),
        ("/soil_analysis/route_suggest/success", "page", 200, False),
        ("/soil_analysis/rokunohe/land-registry", "page", 200, False),
        (
            f"/soil_analysis/analysis-institutions/{data['institution'].pk}/edit/",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/analysis-institutions/{data['institution'].pk}/delete/",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/company/{data['company'].pk}/land_ledger/{data['land_ledger'].pk}/standard_report",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/company/{data['company'].pk}/land_ledger/{data['land_ledger'].pk}/review/",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/company/{data['company'].pk}/land/{data['land'].pk}/detail",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/company/{data['company'].pk}/land/{data['land'].pk}/edit/",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/company/{data['company'].pk}/land/{data['land'].pk}/delete/",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/prefecture/{data['prefecture'].pk}/detail",
            "page",
            200,
            False,
        ),
        (f"/soil_analysis/company/{data['company'].pk}/detail", "page", 200, False),
        (f"/soil_analysis/company/{data['company'].pk}/edit/", "page", 200, False),
        (f"/soil_analysis/company/{data['company'].pk}/delete/", "page", 200, False),
        (
            f"/soil_analysis/company/{data['company'].pk}/land/create",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/review-templates/{data['review_template'].pk}/edit/",
            "page",
            200,
            False,
        ),
        (
            f"/soil_analysis/review-templates/{data['review_template'].pk}/delete/",
            "page",
            200,
            False,
        ),
        ("/soil_analysis/soil-map/upload", "page", 200, True),
        ("/soil_analysis/soil-map/municipality-boundary/upload", "page", 200, True),
    ]
    exercise(
        live_server,
        data,
        "soil_analysis",
        cases,
        extra_check=lambda page, context, server: check_soil_workflows(
            page, context, server, data
        ),
        # 非画面応答は tests/test_http_responses.py 等で確認する。
        django_routes=(
            "soil:chemical_download_sample",
            "soil:land_geocode_address",
            "soil:land_geocode_coordinate",
            "soil:hardness_generate_dummy_csv",
            "soil:hardness_delete_all",
            "soil:chemical_delete_all",
            "soil:land_ledger_create_ajax",
            "soil:prefectures",
            f"/soil_analysis/prefecture/{data['prefecture'].pk}/cities",
            "/soil_analysis/soil-map/imports/00000000-0000-0000-0000-000000000000/step",
            "soil:municipality_soil_recalculate",
        ),
    )
