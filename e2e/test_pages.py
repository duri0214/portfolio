from pathlib import Path
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from playwright.sync_api import expect, sync_playwright

from gmarker.models import NearbyPlace, Place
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
from shopping.models import Product, UserAttribute as ShoppingUserAttribute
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
from kokkai.models import ReadingSupportEntry
from welfare_services.models import Facility
from vietnam_research.models import Market, Symbol, Watchlist


@pytest.mark.django_db(transaction=True)
def test_application_pages(live_server):
    """独立した DB と管理者で各アプリの画面を開き HTML を確認する。"""
    user = get_user_model().objects.create_user(
        "e2e", "e2e@example.test", "test-password", is_staff=True
    )
    staff = UserAttribute.objects.create(user=user, nickname="E2E")
    shopping_staff = ShoppingUserAttribute.objects.create(
        user=user, role="staff", nickname="E2E"
    )
    product = Product.objects.create(
        code="E2E", name="E2E", price=100, description="E2E"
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
    admin = get_user_model().objects.create_superuser(
        "e2e-admin", "admin@example.test", "test-password"
    )
    admin_session = SessionStore()
    admin_session["_auth_user_id"] = str(admin.pk)
    admin_session["_auth_user_backend"] = "django.contrib.auth.backends.ModelBackend"
    admin_session["_auth_user_hash"] = admin.get_session_auth_hash()
    admin_session.save()
    session = SessionStore()
    session["_auth_user_id"] = str(user.pk)
    session["_auth_user_backend"] = "django.contrib.auth.backends.ModelBackend"
    session["_auth_user_hash"] = user.get_session_auth_hash()
    session.save()
    paths = [
        "/",
        "/accounts/register/",
        "/accounts/login/",
        "/ai_agent/",
        "/welfare_services/facility-availability/complete/",
        "/usa_research/financial_results/detail/TEST/",
        "/vietnam_research/",
        "/usa_research/",
        "/gmarker/",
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
        "/soil_analysis/prefectures/",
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
            f"/soil_analysis/prefecture/{prefecture.pk}/cities",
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
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context()
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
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
        page.route(
            "**/*",
            lambda route: (
                route.continue_()
                if route.request.url.startswith(live_server.url)
                else route.abort()
            ),
        )
        for path in paths:
            response = page.goto(live_server.url + path, wait_until="domcontentloaded")
            if response is None or response.status != 200:
                failures.append(
                    f"{path}: {response.status if response else 'no response'}"
                )
            else:
                expect(page.locator("body")).to_be_visible()
        for path in [
            "/linebot_engine/callback/",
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
            response = page.goto(live_server.url + path, wait_until="domcontentloaded")
            if response is None or response.status != 405:
                failures.append(
                    f"{path}: expected 405, got {response.status if response else 'no response'}"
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
            f"/kokkai/reading-support/entries/{entry.pk}/edit/",
            "/kokkai/reading-support/",
            "/kokkai/reading-support/csv-import/",
            "/shopping/store-planning/stores/create/",
            "/soil_analysis/soil-map/upload",
            "/soil_analysis/soil-map/municipality-boundary/upload",
            "/llm_chat/openai-rag-pdfs/",
            "/ai_agent/evaluation/",
        ]:
            response = page.goto(live_server.url + path, wait_until="domcontentloaded")
            if response is None or response.status != 200:
                failures.append(
                    f"{path}: expected 200, got {response.status if response else 'no response'}"
                )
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
        page.wait_for_function("image => image.complete", arg=image.element_handle())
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
        browser.close()
    assert not failures, "\n".join(failures)
