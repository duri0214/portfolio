import pytest

from support import exercise


@pytest.mark.django_db(transaction=True)
def test_linebot_engine_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/linebot_engine/callback/", "request", 405, False),
    ]
    exercise(live_server, data, "linebot_engine", cases)
