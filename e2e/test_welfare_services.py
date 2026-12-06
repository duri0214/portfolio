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
    page.locator("#id_year_month").fill("2025-13")
    page.locator("#id_available_count").fill("2")
    page.get_by_role("button", name="登録する").click()
    expect(page.get_by_text("月は1～12の範囲で入力してください")).to_be_visible()
    page.locator("#id_year_month").fill("2025-02")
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
    - 処理: 不正な年月を送信し、正しい年月で空き状況を登録・更新する。
    - 期待値: 入力エラーが表示され、修正後は更新後の人数が1件表示される。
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
