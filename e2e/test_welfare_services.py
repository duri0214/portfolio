import pytest
from playwright.sync_api import expect

from support import exercise
from welfare_services.models import Facility


def prepare_app(data, monkeypatch):
    facility = Facility.objects.create(name="E2E", address="E2E")
    return {"facility": facility}


def check_availability(page, context, live_server):
    page.goto(live_server.url + "/welfare_services/facility-availability/create/")
    page.locator("#id_facility").select_option(label="E2E")
    page.locator("#id_year_month").fill("2025-02")
    page.locator("#id_available_count").fill("2")
    page.get_by_role("button", name="登録する").click()
    expect(page.get_by_role("heading", name="登録完了")).to_be_visible()
    page.goto(live_server.url + "/welfare_services/facilities/")
    page.get_by_role("row").filter(has_text="E2E").get_by_role(
        "link", name="詳細"
    ).click()
    row = page.get_by_role("row").filter(has_text="2025年02月")
    expect(row.get_by_role("cell", name="2人")).to_be_visible()
    page.goto(live_server.url + "/welfare_services/facility-availability/create/")
    page.locator("#id_facility").select_option(label="E2E")
    page.locator("#id_year_month").fill("2025-02")
    page.locator("#id_available_count").fill("5")
    page.get_by_role("button", name="登録する").click()
    expect(page.get_by_role("heading", name="登録完了")).to_be_visible()
    page.goto(live_server.url + "/welfare_services/facilities/")
    page.get_by_role("row").filter(has_text="E2E").get_by_role(
        "link", name="詳細"
    ).click()
    rows = page.get_by_role("row").filter(has_text="2025年02月")
    expect(rows).to_have_count(1)
    expect(rows.get_by_role("cell", name="5人")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_welfare_services_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開き、同月の空き状況を登録・更新する。
    - 期待値: 画面と応答が返り、施設詳細に更新後の人数が1件表示される。
    """
    data = e2e_data
    cases = [
        ("/welfare_services/facility-availability/complete/", "page", 200, False),
        ("/welfare_services/", "page", 200, False),
        ("/welfare_services/facilities/", "page", 200, False),
        ("/welfare_services/facility-availability/create/", "page", 200, False),
        (f"/welfare_services/facilities/{data['facility'].pk}/", "page", 200, False),
    ]
    exercise(
        live_server,
        data,
        "welfare_services",
        cases,
        extra_check=check_availability,
        django_routes=("welf:fetch_facilities",),
    )
