import pytest
from playwright.sync_api import expect, sync_playwright

from support import exercise


@pytest.mark.django_db(transaction=True)
def test_login_and_logout(live_server, e2e_data):
    """シナリオ:
    - 入力: テストユーザーの正しい認証情報。
    - 処理: ゲストがログインし、ログアウトする。
    - 期待値: ヘッダーの表示がユーザー名からゲストに戻る。
    """
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(live_server.url + "/")
                    else route.abort()
                ),
            )
            page.goto(live_server.url + "/accounts/login/?next=/")
            page.locator('[name="username"]').fill("e2e")
            page.locator('[name="password"]').fill("incorrect-password")
            page.get_by_role("button", name="ログイン").click()
            expect(page.locator(".errorlist")).to_be_visible()
            expect(page.get_by_text("ゲストさん")).to_be_visible()
            page.locator('[name="password"]').fill("test-password")
            page.get_by_role("button", name="ログイン").click()
            expect(page.get_by_text("e2eさん")).to_be_visible()
            page.get_by_role("button", name="LOGOUT").click()
            expect(page.get_by_text("ゲストさん")).to_be_visible()
        finally:
            browser.close()


@pytest.mark.django_db(transaction=True)
def test_accounts_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/accounts/register/", "page", 200, False),
        ("/accounts/activate/invalid/invalid/", "page", 200, False),
        ("/accounts/login/", "page", 200, False),
        ("/accounts/logout/", "request", 405, False),
    ]
    exercise(live_server, data, "accounts", cases)
