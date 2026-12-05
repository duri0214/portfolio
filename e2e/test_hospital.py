from datetime import date

import pytest
from playwright.sync_api import expect

from hospital.models import (
    City,
    CitySector,
    Election,
    ElectionLedger,
    UserAttribute,
    Ward,
    WardType,
)
from support import exercise


def prepare_app(data, monkeypatch):
    user = data["user"]
    UserAttribute.objects.create(
        user=user,
        role=UserAttribute.Role.PATIENT,
        address="E2E",
        date_of_birth=date(1980, 1, 1),
    )
    ward_type = WardType.objects.create(name="E2E")
    ward = Ward.objects.create(abbreviation="E2E", name="E2E", ward_type=ward_type)
    city = City.objects.create(name="E2E")
    sector = CitySector.objects.create(name="E2E", city=city)
    election = Election.objects.create(name="E2E", execution_date=date(2025, 1, 1))
    ledger = ElectionLedger.objects.create(
        election=election, voter=user, vote_ward=ward, vote_city_sector=sector
    )
    return {"ledger": ledger}


def check_ledger_update(page, context, live_server, data):
    ledger_id = data["ledger"].pk
    page.goto(f"{live_server.url}/hospital/election_ledger/update/{ledger_id}/")
    page.locator("#id_billing_method").select_option("2")
    page.locator("#id_remark").fill("画面テストの備考")
    page.get_by_role("button", name="更新", exact=True).click()
    page.goto(f"{live_server.url}/hospital/election_ledger/{ledger_id}/detail/")
    expect(page.get_by_text("画面テストの備考")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_hospital_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 台帳の備考を更新し、詳細画面を開く。
    - 期待値: 更新した備考が詳細画面に表示される。
    """
    data = e2e_data
    cases = [
        ("/hospital/", "page", 200, False),
        ("/hospital/election_ledger/create/", "page", 200, False),
        (f"/hospital/election_ledger/{data['ledger'].pk}/detail/", "page", 200, False),
        (f"/hospital/election_ledger/update/{data['ledger'].pk}/", "page", 200, False),
        (f"/hospital/election_ledger/delete/{data['ledger'].pk}/", "page", 200, False),
    ]
    exercise(
        live_server,
        data,
        "hospital",
        cases,
        extra_check=lambda page, context, server: check_ledger_update(
            page, context, server, data
        ),
        django_routes=("hsp:export_billing_list", "hsp:export_voting_management_list"),
    )
