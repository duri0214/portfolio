import pytest

from support import exercise


@pytest.mark.django_db(transaction=True)
def test_jp_stocks_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/jp_stocks/", "page", 200, False),
        ("/jp_stocks/create-order/", "page", 200, False),
        ("/jp_stocks/order-book/", "page", 200, False),
    ]
    exercise(live_server, data, "jp_stocks", cases)
