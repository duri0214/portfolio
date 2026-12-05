import pytest

from support import exercise


@pytest.mark.django_db(transaction=True)
def test_securities_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/securities/", "page", 200, False),
        ("/securities/companies/", "page", 200, False),
        ("/securities/edinet_code_upload/success", "page", 200, False),
        ("/securities/table_view/counting", "page", 200, False),
        ("/securities/edinet_code_upload/upload", "page", 200, False),
        ("/securities/download_reserve/", "request", 405, False),
    ]
    exercise(live_server, data, "securities", cases)
