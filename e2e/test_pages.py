import base64
import json
from pathlib import Path
from urllib.parse import urlparse
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.utils import timezone
from django.urls import Resolver404, URLResolver, get_resolver, resolve
from playwright.sync_api import expect, sync_playwright

from gmarker.models import NearbyPlace, Place
from gmarker.domain.service.place_candidate_filter import PlaceCandidateFilter
from ai_agent.models import ExecutionObservation
from soil_analysis.domain.service.municipality_soil_map import (
    MunicipalitySoilMapService,
)
from home.domain.valueobject.catalog import Catalog
from hospital.models import City, CitySector, Election, ElectionLedger, Ward, WardType

from rental_shop.models import (
    UserAttribute,
    Warehouse,
    RentalStatus,
    Item,
    Company as RentalCompany,
    BillingPerson,
    BillingStatus,
    Invoice,
)
from shopping.models import (
    Product,
    BuyingHistory,
    UserAttribute as ShoppingUserAttribute,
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
from taxonomy.models import (
    Kingdom,
    Phylum,
    Classification,
    Family,
    Genus,
    Species,
    Breed,
)
from kokkai.models import (
    ReadingSupportEntry,
    Meeting,
    ObservedPerson,
    MeetingScenario,
    ScenarioActor,
    ScenarioPlay,
    ScenarioTurn,
    Speech,
)
from welfare_services.models import Facility
from vietnam_research.models import Market, Symbol, Watchlist


@pytest.mark.django_db(transaction=True)
def test_application_pages(live_server, monkeypatch):
    """独立した DB と管理者で各アプリの画面を開き HTML を確認する。"""
    user = get_user_model().objects.create_user(
        "e2e", "e2e@example.test", "test-password", is_staff=True
    )
    staff = UserAttribute.objects.create(user=user, nickname="E2E")
    shopping_staff = ShoppingUserAttribute.objects.create(
        user=user, role="staff", nickname="E2E"
    )
    product = Product.objects.create(
        code="E2E", name="E2E", price=100, description="E2E", picture="shopping/e2e.png"
    )
    product_image = Path(settings.MEDIA_ROOT) / "shopping" / "e2e.png"
    product_image.parent.mkdir(parents=True, exist_ok=True)
    product_image.write_bytes(
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Zl1sAAAAASUVORK5CYII="
        )
    )
    purchase = BuyingHistory.objects.create(
        product=product, user=user, price=100, quantity=1, stripe_id="e2e"
    )
    warehouse = Warehouse.objects.create(
        code="E2E", name="E2E", width=1, height=1, depth=1
    )
    status = RentalStatus.objects.create(name="E2E")
    item = Item.objects.create(
        serial_number="E2E",
        name="E2E",
        price=100,
        pos_x=0,
        pos_y=0,
        pos_z=0,
        rental_status=status,
        staff=staff,
        warehouse=warehouse,
    )
    NearbyPlace.objects.create(
        category=9,
        place=Place.objects.create(place_id="e2e", name="E2E", location="35,139"),
    )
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
    facility = Facility.objects.create(name="E2E", address="E2E")
    entry = ReadingSupportEntry.objects.create(
        word="E2E", reading="E2E", description="E2E"
    )
    ward_type = WardType.objects.create(name="E2E")
    ward = Ward.objects.create(abbreviation="E2E", name="E2E", ward_type=ward_type)
    city = City.objects.create(name="E2E")
    sector = CitySector.objects.create(name="E2E", city=city)
    election = Election.objects.create(name="E2E", execution_date=date(2025, 1, 1))
    ledger = ElectionLedger.objects.create(
        election=election, voter=user, vote_ward=ward, vote_city_sector=sector
    )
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
    rental_company = RentalCompany.objects.create(name="E2E", address="E2E")
    billing_person = BillingPerson.objects.create(
        company=rental_company, name="E2E", email="e2e@example.test"
    )
    billing_status = BillingStatus.objects.create(name="E2E")
    invoice = Invoice.objects.create(
        company=rental_company,
        billing_person=billing_person,
        billing_status=billing_status,
        staff=staff,
    )
    market = Market.objects.create(code="E2E", name="E2E")
    symbol = Symbol.objects.create(code="E2E", name="E2E", market=market)
    watchlist = Watchlist.objects.create(user=user, symbol=symbol)
    meeting = Meeting.objects.create(
        meeting_date=date(2025, 1, 1),
        session_number=1,
        house="E2E",
        committee="E2E",
        meeting_number="1",
        min_id="E2E",
        url="https://example.test/",
    )
    person = ObservedPerson.objects.create(name="E2E")
    scenario = MeetingScenario.objects.create(
        meeting=meeting,
        version=1,
        source_hash="e2e",
        prompt_version="e2e",
        generator_model="e2e",
        title="E2E",
        overview="E2E",
        success_label="E2E",
        failure_label="E2E",
        judgment_criteria="E2E",
    )
    actor = ScenarioActor.objects.create(scenario=scenario, display_order=1, name="E2E")
    play = ScenarioPlay.objects.create(
        scenario=scenario, selected_actor=actor, completed_at=timezone.now()
    )
    other_actor = ScenarioActor.objects.create(
        scenario=scenario, display_order=2, name="Other"
    )
    speech = Speech.objects.create(
        meeting=meeting, speaker_name="Other", speech_text="E2E", speech_order=1
    )
    ScenarioTurn.objects.create(
        scenario=scenario,
        turn_number=1,
        actor=other_actor,
        dialogue="E2E",
        evidence_speech=speech,
        evidence_note="E2E",
    )
    active_play = ScenarioPlay.objects.create(scenario=scenario, selected_actor=actor)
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
    result_dir = Path(settings.MEDIA_ROOT) / "video_cue" / "e2e"
    result_dir.mkdir(parents=True)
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
    ExecutionObservation.objects.create(
        run_id="e2e",
        domain="due_diligence",
        model_name="e2e",
        started_at=timezone.now(),
        status="completed",
        registered_tools=[],
        calls=[],
        investigation_input={"company": "E2E"},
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
    stats = SimpleNamespace(
        total_chunk_count=0,
        total_character_count=0,
        total_source_count=0,
        word_frequencies=[],
        source_volumes=[],
        date_volumes=[],
    )
    stats_service = MagicMock()
    stats_service.return_value.build_stats.return_value = stats
    monkeypatch.setattr(
        "llm_chat.views.RokunoheMinutesCollectionStatsService", stats_service
    )
    repository = MagicMock()
    repository.return_value.count_collection_items.return_value = 0
    repository.return_value.list_collection_items.return_value = []
    monkeypatch.setattr("llm_chat.views.RokunoheMinutesRagRepository", repository)
    admin = get_user_model().objects.create_superuser(
        "e2e-admin", "admin@example.test", "test-password"
    )
    admin_session = SessionStore()
    admin_session["_auth_user_id"] = str(admin.pk)
    admin_session["_auth_user_backend"] = "django.contrib.auth.backends.ModelBackend"
    admin_session["_auth_user_hash"] = admin.get_session_auth_hash()
    admin_session.save()
    session = SessionStore()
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
    session["_auth_user_id"] = str(user.pk)
    session["_auth_user_backend"] = "django.contrib.auth.backends.ModelBackend"
    session["_auth_user_hash"] = user.get_session_auth_hash()
    session.save()
    paths = [
        "/",
        "/accounts/register/",
        "/accounts/activate/invalid/invalid/",
        "/accounts/login/",
        "/ai_agent/",
        "/welfare_services/facility-availability/complete/",
        "/usa_research/financial_results/detail/TEST/",
        "/vietnam_research/",
        "/usa_research/",
        "/gmarker/",
        "/gmarker/search/9",
        "/gmarker/candidates/shibuya-craft-beer/",
        "/soil_analysis/soil-map/municipality/01234",
        "/soil_analysis/chemical/association/field_row/0",
        "/shopping/",
        "/rental_shop/",
        "/taxonomy/",
        "/soil_analysis/",
        "/securities/",
        "/hospital/",
        "/llm_chat/",
        "/ai_agent/due-diligence/",
        "/jp_stocks/",
        "/welfare_services/",
        "/kokkai/",
        "/bank/",
        "/video_cue/",
        "/apache_access/",
        "/vietnam_research/market/",
        "/vietnam_research/economy/",
        "/vietnam_research/tools/",
        "/vietnam_research/watchlist/",
        "/usa_research/financial_results/",
        "/usa_research/financial_results/create/",
        "/gmarker/coord/create/",
        "/shopping/store-planning/",
        "/shopping/product/create/single/",
        "/shopping/product/create/bulk/",
        "/shopping/staff/create/",
        "/rental_shop/create/",
        "/rental_shop/invoice/create/",
        "/rental_shop/invoice/list/",
        "/taxonomy/breeds/",
        "/taxonomy/breeds/new/",
        "/taxonomy/llm-candidates/",
        "/taxonomy/observation/",
        "/soil_analysis/analysis-institutions/",
        "/soil_analysis/analysis-institutions/create/",
        "/soil_analysis/company-fields/",
        "/soil_analysis/review-templates/",
        "/soil_analysis/review-templates/create/",
        "/securities/companies/",
        "/hospital/election_ledger/create/",
        "/jp_stocks/create-order/",
        "/jp_stocks/order-book/",
        "/welfare_services/facilities/",
        "/welfare_services/facility-availability/create/",
        "/kokkai/traceability/",
        "/bank/accounts/",
        "/bank/analysis/mufg-living-cost/",
        "/bank/analysis/mufg-category-monthly/",
        "/bank/upload/mufg-deposit/",
        "/vietnam_research/article/create/",
        "/vietnam_research/watchlist/create/",
        "/taxonomy/llm-candidates/new/",
        "/taxonomy/kingdom/create/",
        "/taxonomy/phylum/create/",
        "/taxonomy/classification/create/",
        "/taxonomy/family/create/",
        "/taxonomy/genus/create/",
        "/taxonomy/species/create/",
        "/taxonomy/breed/create/",
        "/taxonomy/tag/create/",
        "/soil_analysis/company/create",
        "/soil_analysis/chemical/upload",
        "/soil_analysis/hardness/upload",
        "/soil_analysis/route_suggest/upload",
        "/soil_analysis/farmland-risk",
        "/soil_analysis/chemical/association",
        "/soil_analysis/hardness/association",
        "/soil_analysis/hardness/association/field_group/1",
        "/soil_analysis/route_suggest/ordering",
        "/soil_analysis/picture/land/associate",
        "/soil_analysis/picture/land/associate/result",
        "/soil_analysis/chemical/success",
        "/soil_analysis/chemical/association/success",
        "/soil_analysis/hardness/success",
        "/soil_analysis/hardness/association/success",
        "/soil_analysis/route_suggest/success",
        "/soil_analysis/rokunohe/land-registry",
        "/securities/edinet_code_upload/success",
        "/securities/table_view/counting",
        "/securities/edinet_code_upload/upload",
        "/llm_chat/rokunohe-minutes/",
        "/llm_chat/riddle_admin/",
    ]
    paths.extend(f"/{catalog.detail_path}" for catalog in Catalog.all())
    paths.extend(
        [
            f"/rental_shop/rent/{item.pk}/",
            f"/rental_shop/reset/{warehouse.pk}/",
        ]
    )
    paths.extend(
        [
            f"/shopping/payment/confirm/{product.pk}/",
            f"/shopping/payment/complete/{purchase.pk}/",
        ]
    )
    paths.append("/video_cue/e2e/")
    paths.extend(
        [
            f"/soil_analysis/analysis-institutions/{institution.pk}/edit/",
            f"/soil_analysis/analysis-institutions/{institution.pk}/delete/",
            f"/soil_analysis/company/{company.pk}/land_ledger/{land_ledger.pk}/standard_report",
            f"/soil_analysis/company/{company.pk}/land_ledger/{land_ledger.pk}/review/",
        ]
    )
    paths.extend(
        [
            f"/kokkai/scenario/play/{active_play.play_id}/",
            f"/kokkai/scenario/play/{play.play_id}/result/",
        ]
    )
    paths.extend(
        [
            f"/kokkai/meeting/{meeting.pk}/",
            f"/kokkai/politicians/{person.pk}/",
            f"/kokkai/scenario/{scenario.pk}/actors/",
        ]
    )
    paths.extend(
        [
            f"/vietnam_research/watchlist/edit/{watchlist.pk}/",
            f"/vietnam_research/watchlist/delete/{watchlist.pk}/",
        ]
    )
    paths.extend(
        [
            f"/rental_shop/invoice/detail/{invoice.pk}/",
            f"/rental_shop/invoice/list/{billing_status.pk}/",
        ]
    )
    paths.extend(
        [
            f"/soil_analysis/company/{company.pk}/land/{land.pk}/detail",
            f"/soil_analysis/company/{company.pk}/land/{land.pk}/edit/",
            f"/soil_analysis/company/{company.pk}/land/{land.pk}/delete/",
            f"/soil_analysis/prefecture/{prefecture.pk}/detail",
        ]
    )
    paths.extend(
        [
            f"/soil_analysis/company/{company.pk}/detail",
            f"/soil_analysis/company/{company.pk}/edit/",
            f"/soil_analysis/company/{company.pk}/delete/",
            f"/soil_analysis/company/{company.pk}/land/create",
            f"/soil_analysis/review-templates/{review_template.pk}/edit/",
            f"/soil_analysis/review-templates/{review_template.pk}/delete/",
        ]
    )
    paths.extend(
        [
            f"/hospital/election_ledger/{ledger.pk}/detail/",
            f"/hospital/election_ledger/update/{ledger.pk}/",
            f"/hospital/election_ledger/delete/{ledger.pk}/",
        ]
    )
    paths.extend(
        [
            f"/shopping/product/detail/{product.pk}/",
            f"/shopping/product/edit/{product.pk}/",
            f"/shopping/staff/detail/{shopping_staff.pk}/",
            f"/shopping/staff/edit/{shopping_staff.pk}/",
            f"/rental_shop/detail/{item.pk}/",
        ]
    )
    paths.extend(
        [
            f"/taxonomy/breeds/{breed.pk}/",
            f"/taxonomy/breeds/{breed.pk}/edit/",
            f"/taxonomy/breeds/{breed.pk}/delete/",
            f"/welfare_services/facilities/{facility.pk}/",
        ]
    )
    failures = []
    visited = set()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context()
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        page = None
        try:
            context.add_cookies(
                [
                    {
                        "name": "sessionid",
                        "value": session.session_key,
                        "url": live_server.url,
                    }
                ]
            )
            page = context.new_page()

            def record_url(url):
                try:
                    visited.add(resolve(urlparse(url).path).route)
                except Resolver404:
                    pass

            page.on(
                "response",
                lambda response: (
                    record_url(response.url)
                    if response.request.is_navigation_request()
                    else None
                ),
            )
            original_get = context.request.get

            def get_and_record(*args, **kwargs):
                response = original_get(*args, **kwargs)
                record_url(response.url)
                return response

            context.request.get = get_and_record
            page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(live_server.url)
                    else route.abort()
                ),
            )
            for path in paths:
                response = page.goto(
                    live_server.url + path, wait_until="domcontentloaded"
                )
                if response is None or response.status != 200:
                    failures.append(
                        f"{path}: {response.status if response else 'no response'}"
                    )
                else:
                    if (
                        urlparse(response.url).path
                        != urlparse(live_server.url + path).path
                    ):
                        failures.append(f"{path}: redirected to {response.url}")
                    if "text/html" not in response.headers.get("content-type", ""):
                        failures.append(f"{path}: expected HTML")
                    expect(page.locator("body")).to_be_visible()
                    if not page.locator("body").inner_text().strip():
                        failures.append(f"{path}: empty page")
            for path in [
                "/accounts/logout/",
                "/linebot_engine/callback/",
                "/vietnam_research/likes/1/",
                "/taxonomy/llm-candidates/jobs/1/step/",
                "/soil_analysis/land/geocode/address",
                "/soil_analysis/land/geocode/coordinate",
                "/soil_analysis/hardness/generate_csv",
                "/welfare_services/fetch-facilities/",
                "/kokkai/traceability/imports/00000000-0000-0000-0000-000000000000/step/",
                "/ai_agent/due-diligence/example/retry/",
                "/llm_chat/sync/",
                "/llm_chat/riddle_admin/upload/",
                "/taxonomy/llm-candidates/1/approve/",
                "/taxonomy/llm-candidates/1/reject/",
                "/taxonomy/llm-candidates/approve-all/",
                "/taxonomy/llm-candidates/reject-all/",
                "/bank/upload/mufg-deposit/delete/",
                "/soil_analysis/hardness/delete_all",
                "/soil_analysis/chemical/delete_all/",
                "/llm_chat/streaming/result_save/",
                "/llm_chat/clear_chat_logs/",
                "/video_cue/api/results/example/",
                "/securities/download_reserve/",
            ]:
                response = page.goto(
                    live_server.url + path, wait_until="domcontentloaded"
                )
                if response is None or response.status != 405:
                    failures.append(
                        f"{path}: expected 405, got {response.status if response else 'no response'}"
                    )
            for path in [
                "/soil_analysis/land-ledger/create-ajax/",
                "/soil_analysis/prefectures/",
                f"/soil_analysis/prefecture/{prefecture.pk}/cities",
            ]:
                response = context.request.get(live_server.url + path)
                if response.status != 200:
                    failures.append(f"{path}: expected 200, got {response.status}")
            for path in [
                "/robots.txt",
                "/sitemap.xml",
                f"/rental_shop/ajax/load-billing-persons/?company_id={rental_company.pk}",
            ]:
                response = context.request.get(live_server.url + path)
                if response.status != 200:
                    failures.append(f"{path}: expected 200, got {response.status}")
            response = context.request.get(
                live_server.url + "/media/video_cue/e2e/analysis.json"
            )
            if response.status != 404:
                failures.append(
                    f"private video file: expected 404, got {response.status}"
                )
            for path in [
                "/bank/accounts/sample-csv/",
                "/llm_chat/riddle_admin/sample_csv/",
                "/soil_analysis/chemical/download_sample/",
            ]:
                response = context.request.get(live_server.url + path)
                if response.status != 200:
                    failures.append(f"{path}: expected 200, got {response.status}")
            response = context.request.get(
                live_server.url + "/gmarker/candidates/e2e-nonexistent/"
            )
            if response.status != 404:
                failures.append(
                    f"unknown map profile: expected 404, got {response.status}"
                )
            for path, expected in [
                ("/hospital/export/billing-list/", 400),
                ("/hospital/export/voting-management-list/", 400),
                ("/soil_analysis/chemical/association/field_row/1", 404),
                ("/soil_analysis/soil-map/municipality/invalid", 404),
                ("/llm_chat/streaming/", 404),
                ("/llm_chat/rokunohe-collection-stats/", 403),
                ("/llm_chat/rokunohe-collection-viewer/", 403),
            ]:
                response = context.request.get(live_server.url + path)
                if response.status != expected:
                    failures.append(
                        f"{path}: expected {expected}, got {response.status}"
                    )
            response = context.request.get(
                live_server.url + "/video_cue/e2e/media/highlight/"
            )
            if response.status != 200 or response.body() != b"e2e-video":
                failures.append(
                    f"video media: expected video bytes, got {response.status}"
                )
            context.add_cookies(
                [
                    {
                        "name": "sessionid",
                        "value": admin_session.session_key,
                        "url": live_server.url,
                    }
                ]
            )
            for path in [
                "/ai_agent/due-diligence/e2e-missing/",
                "/ai_agent/due-diligence/e2e-missing/candidates/",
            ]:
                response = context.request.get(live_server.url + path)
                if response.status != 404:
                    failures.append(f"{path}: expected 404, got {response.status}")
            response = context.request.get(
                live_server.url + "/llm_chat/openai-rag-pdfs/samples/e2e-missing.pdf/"
            )
            if response.status != 404:
                failures.append(f"missing pdf: expected 404, got {response.status}")
            for path in [
                "/llm_chat/openai-rag-pdfs/upload/",
                "/llm_chat/openai-rag-pdfs/1/delete/",
                "/llm_chat/openai-rag-pdfs/collection-delete-all/",
                "/llm_chat/rokunohe-pdf-download/",
                "/llm_chat/rokunohe-pdf-single-import/",
                "/llm_chat/rokunohe-vector-db-reset/",
                "/soil_analysis/soil-map/imports/00000000-0000-0000-0000-000000000000/step",
                "/soil_analysis/soil-map/municipality-areas/recalculate",
            ]:
                response = context.request.get(live_server.url + path)
                if response.status != 405:
                    failures.append(f"{path}: expected 405, got {response.status}")
            response = context.request.get(
                live_server.url + "/kokkai/reading-support/csv-template/"
            )
            if response.status != 200:
                failures.append(
                    f"reading support csv: expected 200, got {response.status}"
                )
            for path in [
                f"/kokkai/reading-support/entries/{entry.pk}/edit/",
                "/kokkai/reading-support/",
                "/kokkai/reading-support/csv-import/",
                "/shopping/store-planning/stores/create/",
                "/soil_analysis/soil-map/upload",
                "/soil_analysis/soil-map/municipality-boundary/upload",
                "/llm_chat/openai-rag-pdfs/",
                "/llm_chat/openai-rag-pdfs/collection-viewer/",
                "/ai_agent/evaluation/",
                "/ai_agent/due-diligence/e2e/",
                "/llm_chat/rokunohe-collection-stats/",
                "/llm_chat/rokunohe-collection-viewer/",
            ]:
                response = page.goto(
                    live_server.url + path, wait_until="domcontentloaded"
                )
                if response is None or response.status != 200:
                    failures.append(
                        f"{path}: expected 200, got {response.status if response else 'no response'}"
                    )
                else:
                    if (
                        urlparse(response.url).path
                        != urlparse(live_server.url + path).path
                    ):
                        failures.append(f"{path}: redirected to {response.url}")
                    if "text/html" not in response.headers.get("content-type", ""):
                        failures.append(f"{path}: expected HTML")
                    expect(page.locator("body")).to_be_visible()
                    if not page.locator("body").inner_text().strip():
                        failures.append(f"{path}: empty page")
            response = page.goto(
                live_server.url + f"/kokkai/reading-support/entries/{entry.pk}/delete/"
            )
            if response is None or response.status != 405:
                failures.append("reading support delete: expected 405")
            context.add_cookies(
                [
                    {
                        "name": "sessionid",
                        "value": session.session_key,
                        "url": live_server.url,
                    }
                ]
            )
            page.goto(live_server.url + "/", wait_until="domcontentloaded")
            image = page.locator("img[src^='/static/']").first
            expect(image).to_be_visible()
            page.wait_for_function(
                "image => image.complete", arg=image.element_handle()
            )
            if not image.evaluate("image => image.naturalWidth > 0"):
                failures.append("static image failed to load")
            page.locator(".card-footer a").first.click()
            if page.url == live_server.url + "/":
                failures.append("catalog navigation did not change the page")
            if failures:
                Path("test-results").mkdir(exist_ok=True)
                page.screenshot(path="test-results/failure.png")
                context.tracing.stop(path="test-results/trace.zip")
            else:
                context.tracing.stop()
        except Exception:
            Path("test-results").mkdir(exist_ok=True)
            try:
                if page is not None:
                    page.screenshot(path="test-results/exception.png")
            finally:
                context.tracing.stop(path="test-results/trace.zip")
            raise
        finally:
            browser.close()
    assert not failures, "\n".join(failures)

    def url_patterns(patterns, prefix=""):
        for pattern in patterns:
            route = prefix + str(pattern.pattern)
            if isinstance(pattern, URLResolver):
                if route == "admin/":
                    continue
                yield from url_patterns(pattern.url_patterns, route)
            else:
                yield route

    uncovered = set(url_patterns(get_resolver().url_patterns)) - visited
    assert not uncovered, f"URL patterns missing: {sorted(uncovered)}"


@pytest.mark.django_db(transaction=True)
def test_breed_tags_update_page(live_server):
    """Check that the removed legacy URL returns 404."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        response = page.goto(
            live_server.url + "/taxonomy/breed_tag/update/",
            wait_until="domcontentloaded",
        )
        assert response is not None and response.status == 404
        browser.close()
