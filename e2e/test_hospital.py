from datetime import date

import pytest
from django.contrib.auth import get_user_model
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
    nurses = []
    for experience_years, username in ((10, "e2e-nurse-one"), (2, "e2e-nurse-two")):
        nurse = get_user_model().objects.create_user(username, password="test-password")
        UserAttribute.objects.create(
            user=nurse,
            role=UserAttribute.Role.STAFF,
            address="E2E",
            date_of_birth=date(1990, 1, 1),
            experience_years=experience_years,
        )
        nurses.append(nurse)
    election = Election.objects.create(name="E2E", execution_date=date(2025, 1, 1))
    ledger = ElectionLedger.objects.create(
        election=election, voter=user, vote_ward=ward, vote_city_sector=sector
    )
    return {"ledger": ledger, "new_ward": new_ward, "nurses": nurses}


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


def check_nurse_schedule(page, context, live_server, data):
    page.set_viewport_size({"width": 600, "height": 900})
    page.goto(f"{live_server.url}/hospital/?tab=schedule&month=2027-01")
    expect(page.get_by_role("heading", name="2027年1月の勤務表")).to_be_visible()
    manager_button = page.get_by_role("button", name="メンバー・勤務条件を管理")
    expect(manager_button).to_have_attribute("aria-disabled", "true")
    expect(manager_button).to_have_attribute(
        "title", "管理者権限でログインすると利用できます。"
    )
    manager_button.click(force=True)
    assert "portfolio-error-feedback-shake" in manager_button.get_attribute("class")
    expect(page.locator("#hospital-permission-feedback")).to_be_visible()
    expect(page.locator("#hospital-permission-feedback")).to_contain_text(
        "管理者でログインしてください"
    )

    month_input = page.locator('input[type="month"][name="month"]')
    show_button = page.locator('form[method="get"] button[type="submit"]')
    previous_button = page.get_by_role("link", name="前月")
    next_button = page.get_by_role("link", name="翌月")
    heights = [
        locator.evaluate("element => element.getBoundingClientRect().height")
        for locator in (month_input, show_button, previous_button, next_button)
    ]
    assert max(heights) - min(heights) <= 2, heights
    assert show_button.evaluate("element => getComputedStyle(element).whiteSpace") == (
        "nowrap"
    )

    for state in ("off", "preferred", "empty"):
        cell = page.locator(
            'button[name="cell"]' f'[value="{data["nurses"][0].pk}:2027-01-05"]'
        )
        cell.click()
        assert f"is-{state}" in cell.get_attribute("class")

    for state in ("off", "preferred"):
        guide_icon = page.locator(f'[role="group"] .schedule-legend-{state}')
        legend_icon = page.locator(
            f'[aria-label="勤務表の凡例"] .schedule-legend-{state}'
        )
        assert guide_icon.evaluate(
            "element => getComputedStyle(element).color"
        ) == legend_icon.evaluate("element => getComputedStyle(element).color")
        assert (
            guide_icon.locator("xpath=..").evaluate(
                "element => getComputedStyle(element).alignItems"
            )
            == "center"
        )

    page.get_by_text("勤務予定を個別に管理", exact=True).click()
    expect(page.get_by_role("link", name="勤務予定を手動で追加")).to_be_visible()

    page.goto(f"{live_server.url}/hospital/nurse-workdays/generate/?month=2027-01")
    expect(page.locator("#id_minimum_experience_years")).to_be_visible()
    expect(page.locator("#id_minimum_experienced_nurses_per_workday")).to_be_visible()
    month_input = page.locator("#id_month")
    expect(month_input).to_have_attribute("type", "text")
    expect(month_input).to_have_attribute("pattern", "[0-9]{4}-(0[1-9]|1[0-2])")
    month_input.fill("2027-88")
    assert month_input.evaluate("element => element.validity.patternMismatch")
    generation_url = page.url
    page.get_by_role("button", name="この月の勤務表を自動作成").click()
    expect(page).to_have_url(generation_url)
    expect(month_input).to_have_value("2027-88")
    month_input.fill("2027-01")
    page.locator("#id_required_nurses_per_workday").fill("1")
    page.locator("#id_minimum_experience_years").fill("5")
    page.locator("#id_minimum_experienced_nurses_per_workday").fill("1")
    page.get_by_role("button", name="この月の勤務表を自動作成").click()
    expect(
        page.get_by_role("status").filter(has_text="17日 × 1人 = 17件")
    ).to_be_visible()


def check_nurse_member_management(page, context, live_server, data):
    context.clear_cookies()
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["admin_session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.goto(f"{live_server.url}/hospital/nurse-members/")
    expect(page.get_by_role("heading", name="メンバー・勤務条件")).to_be_visible()
    expect(page.get_by_role("row").filter(has_text="e2e-nurse-one")).to_be_visible()

    page.get_by_role("link", name="看護師メンバーを追加").click()
    page.locator("#id_name").fill("画面テスト看護師")
    page.locator("#id_experience_years").fill("8")
    page.locator("#id_can_supervise_new_staff").check()
    page.locator("#id_contract_work_ratio").fill("80")
    page.locator("#id_max_consecutive_workdays").fill("4")
    page.get_by_role("button", name="保存").click()

    member_row = page.get_by_role("row").filter(has_text="画面テスト看護師")
    expect(member_row).to_contain_text("8年")
    expect(member_row).to_contain_text("80%")
    member_row.get_by_role("link", name="編集").click()
    page.locator("#id_experience_years").fill("9")
    page.locator("#id_requires_supervision").check()
    page.get_by_role("button", name="保存").click()

    member_row = page.get_by_role("row").filter(has_text="画面テスト看護師")
    expect(member_row).to_contain_text("9年")
    expect(member_row).to_contain_text("指導者が必要")

    page.goto(f"{live_server.url}/hospital/nurse-workdays/create/?month=2027-01")
    expect(
        page.locator("#id_nurse option").filter(has_text="画面テスト看護師")
    ).to_have_count(1)


def check_hospital_workflows(page, context, live_server, data):
    check_nurse_schedule(page, context, live_server, data)
    check_ledger_update(page, context, live_server, data)
    check_ledger_registration_and_delete(page, context, live_server, data)
    check_nurse_member_management(page, context, live_server, data)


@pytest.mark.django_db(transaction=True)
def test_hospital_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL、台帳データ、経験年数の異なる看護師。
    - 処理: 経験者条件で勤務表を作成し、台帳の登録・更新・削除を画面操作する。
    - 期待値: 経験者条件を入力でき、勤務表と台帳の変更が画面に反映される。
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
        django_routes=(
            "hsp:export_billing_list",
            "hsp:export_voting_management_list",
            "hsp:nurse_workday_list",
            "hsp:nurse_workday_create",
            "hsp:nurse_workday_schedule_create",
            "hsp:nurse_workday_preference_toggle",
            "hsp:nurse_member_list",
            "hsp:nurse_member_create",
            "/hospital/nurse-workdays/1/update/",
            "/hospital/nurse-workdays/1/delete/",
        ),
    )
