import pytest
from playwright.sync_api import expect, sync_playwright

from support import exercise


@pytest.mark.django_db(transaction=True)
def test_register_and_activate(live_server, e2e_data, settings, monkeypatch):
    """シナリオ:
    - 入力: 未登録のメールアドレスとパスワード。
    - 処理: 仮登録し、テスト用のメール送信先で受け取った認証 URL を開く。
    - 期待値: 仮登録と本登録の完了画面が表示される。
    """
    settings.ACCOUNT_EMAIL_SEND_ENABLED = True
    activation_urls = []

    def capture_mail(*, to, activation_url, activation_expires_at):
        activation_urls.append(activation_url)
        return True

    monkeypatch.setattr(
        "accounts.views.RegistrationMailService.send_activation_mail", capture_mail
    )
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
            page.goto(live_server.url + "/accounts/register/")
            page.locator("#id_email").fill("new@example.test")
            page.locator("#id_password1").fill("Strong-password-123")
            page.locator("#id_password2").fill("Strong-password-123")
            page.get_by_role("button", name="仮登録する").click()
            expect(
                page.get_by_role("heading", name="仮登録を受け付けました")
            ).to_be_visible()
            assert len(activation_urls) == 1
            page.goto(activation_urls[0])
            expect(
                page.get_by_role("heading", name="本登録が完了しました")
            ).to_be_visible()
        finally:
            browser.close()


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
    ]
    exercise(live_server, data, "accounts", cases, django_routes=("logout",))
