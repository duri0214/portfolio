from datetime import date
from types import SimpleNamespace

import pytest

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


@pytest.mark.django_db(transaction=True)
def test_soil_analysis_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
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
        ("/soil_analysis/land/geocode/address", "request", 405, False),
        ("/soil_analysis/land/geocode/coordinate", "request", 405, False),
        ("/soil_analysis/hardness/generate_csv", "request", 405, False),
        ("/soil_analysis/hardness/delete_all", "request", 405, False),
        ("/soil_analysis/chemical/delete_all/", "request", 405, False),
        ("/soil_analysis/land-ledger/create-ajax/", "request", 200, False),
        ("/soil_analysis/prefectures/", "request", 200, False),
        (
            f"/soil_analysis/prefecture/{data['prefecture'].pk}/cities",
            "request",
            200,
            False,
        ),
        ("/soil_analysis/chemical/association/field_row/1", "request", 404, False),
        ("/soil_analysis/soil-map/municipality/invalid", "request", 404, False),
        (
            "/soil_analysis/soil-map/imports/00000000-0000-0000-0000-000000000000/step",
            "request",
            405,
            True,
        ),
        (
            "/soil_analysis/soil-map/municipality-areas/recalculate",
            "request",
            405,
            True,
        ),
        ("/soil_analysis/soil-map/upload", "page", 200, True),
        ("/soil_analysis/soil-map/municipality-boundary/upload", "page", 200, True),
    ]
    exercise(
        live_server,
        data,
        "soil_analysis",
        cases,
        # tests/test_chemical_association_views.py で内容まで確認する。
        django_routes=("soil:chemical_download_sample",),
    )
