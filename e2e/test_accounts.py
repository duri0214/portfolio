import pytest

from support import exercise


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
