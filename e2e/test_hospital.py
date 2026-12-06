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
    new_ward = Ward.objects.create(
        abbreviation="E2E-NEW", name="画面テスト病棟", ward_type=ward_type
    )
    election = Election.objects.create(name="E2E", execution_date=date(2025, 1, 1))
    ledger = ElectionLedger.objects.create(
        election=election, voter=user, vote_ward=ward, vote_city_sector=sector
    )
    return {"ledger": ledger, "new_ward": new_ward}


def check_ledger_update(page, context, live_server, data):
    ledger_id = data["ledger"].pk
    page.goto(f"{live_server.url}/hospital/election_ledger/update/{ledger_id}/")
    page.locator("#id_billing_method").select_option("2")
    page.locator("#id_remark").fill("画面テストの備考")
    page.get_by_role("button", name="更新", exact=True).click()
    page.goto(f"{live_server.url}/hospital/election_ledger/{ledger_id}/detail/")
    expect(page.get_by_text("画面テストの備考")).to_be_visible()


def check_ledger_registration_and_delete(page, context, live_server, data):
    page.goto(live_server.url + "/hospital/election_ledger/create/")
    page.locator("#id_election").select_option(str(data["ledger"].election_id))
    page.locator("#id_voter").select_option(str(data["ledger"].voter_id))
    page.locator("#id_vote_ward").select_option(str(data["new_ward"].pk))
    page.locator("#id_vote_city_sector").select_option(
        str(data["ledger"].vote_city_sector_id)
    )
    page.locator("#id_remark").fill("画面テストの新規記録")
    page.get_by_role("button", name="送信").click()

    row = page.get_by_role("row").filter(has_text="画面テスト病棟")
    expect(row).to_be_visible()
    row.get_by_role("link", name="詳細").click()
    expect(page.get_by_text("画面テスト病棟")).to_be_visible()
    expect(page.get_by_text("画面テストの新規記録")).to_be_visible()
    page.goto(live_server.url + "/hospital/")
    row = page.get_by_role("row").filter(has_text="画面テスト病棟")
    row.get_by_role("link", name="削除").click()
    expect(page.get_by_role("heading", name="投票記録の削除")).to_be_visible()
    page.get_by_role("button", name="削除").click()
    expect(page.get_by_role("row").filter(has_text="画面テスト病棟")).to_have_count(0)


def check_hospital_workflows(page, context, live_server, data):
    check_ledger_update(page, context, live_server, data)
    check_ledger_registration_and_delete(page, context, live_server, data)


@pytest.mark.django_db(transaction=True)
def test_hospital_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 台帳の登録・更新・削除を画面操作する。
    - 期待値: 追加した台帳の備考を詳細で確認し、更新後に削除できる。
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
        extra_check=lambda page, context, server: check_hospital_workflows(
            page, context, server, data
        ),
        django_routes=("hsp:export_billing_list", "hsp:export_voting_management_list"),
    )
