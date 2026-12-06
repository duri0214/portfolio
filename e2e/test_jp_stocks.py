import pytest
from playwright.sync_api import expect

from support import exercise


def check_order(page, context, live_server):
    page.goto(live_server.url + "/jp_stocks/create-order/")
    page.locator("#quantity").fill("17")
    page.get_by_role("button", name="注文を送信").click()
    expect(page).to_have_url(live_server.url + "/jp_stocks/create-order/")
    expect(page.locator("#price")).to_be_visible()

    page.locator("#price").fill("1234")
    page.locator("#quantity").fill("17")
    page.get_by_role("button", name="注文を送信").click()
    expect(page.get_by_role("heading", name="Order Book")).to_be_visible()
    expect(
        page.get_by_role("row")
        .filter(has_text="buy")
        .filter(has_text="1234")
        .filter(has_text="17")
    ).to_have_count(1)
    page.get_by_role("link", name="注文を作成").click()
    page.locator('label[for="side-sell"]').click()
    page.locator("#price").fill("1500")
    page.locator("#quantity").fill("8")
    page.get_by_role("button", name="注文を送信").click()
    expect(
        page.get_by_role("row")
        .filter(has_text="sell")
        .filter(has_text="1500")
        .filter(has_text="8")
    ).to_have_count(1)


@pytest.mark.django_db(transaction=True)
def test_jp_stocks_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 買い注文を送り、売り注文に切り替えて送信する。
    - 期待値: 板の元注文にそれぞれの区分・価格・数量が表示される。
    """
    data = e2e_data
    cases = [
        ("/jp_stocks/", "page", 200, False),
        ("/jp_stocks/create-order/", "page", 200, False),
        ("/jp_stocks/order-book/", "page", 200, False),
    ]
    exercise(live_server, data, "jp_stocks", cases, extra_check=check_order)
