import pytest
from playwright.sync_api import expect

from support import exercise
from usa_research.models import Unit


def prepare_app(data, monkeypatch):
    Unit.objects.create(name="USD")
    return {}


def check_financial_registration(page, context, live_server):
    page.goto(live_server.url + "/usa_research/financial_results/create/")
    page.locator("#id_recorded_date").fill("2025-01-01")
    page.locator("#id_ticker").fill("E2E")
    page.locator('[name="quarter"][value="1"]').check()
    page.locator("#id_eps_unit").select_option(label="USD")
    page.locator("#id_sales_unit").select_option(label="USD")
    for name in (
        "eps_estimate",
        "eps_actual",
        "sales_estimate",
        "sales_actual",
        "y_over_y_growth_rate",
    ):
        page.locator(f"#id_{name}").fill("1")
    page.get_by_role("button", name="保存する").click()
    expect(page.get_by_text("E2E", exact=True)).to_be_visible()
    page.get_by_role("row").filter(has_text="E2E").get_by_role(
        "link", name="詳細を見る"
    ).click()
    expect(page.get_by_role("heading", name="決算詳細: E2E")).to_be_visible()
    expect(page.get_by_text("1Q", exact=True)).to_be_visible()
    context.clear_cookies()
    page.goto(live_server.url + "/usa_research/financial_results/create/")
    expect(page).to_have_url(
        live_server.url
        + "/accounts/login/?next=/usa_research/financial_results/create/"
    )
    expect(page.get_by_role("button", name="ログイン")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_usa_research_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 決算を登録して詳細を開き、未認証で登録画面を開く。
    - 期待値: 詳細に四半期が表示され、未認証時はログイン画面に遷移する。
    """
    data = e2e_data
    cases = [
        ("/usa_research/financial_results/detail/TEST/", "page", 200, False),
        ("/usa_research/", "page", 200, False),
        ("/usa_research/financial_results/", "page", 200, False),
        ("/usa_research/financial_results/create/", "page", 200, False),
    ]
    exercise(
        live_server,
        data,
        "usa_research",
        cases,
        extra_check=check_financial_registration,
    )
