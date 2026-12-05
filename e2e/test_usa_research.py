import pytest

from support import exercise


@pytest.mark.django_db(transaction=True)
def test_usa_research_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/usa_research/financial_results/detail/TEST/", "page", 200, False),
        ("/usa_research/", "page", 200, False),
        ("/usa_research/financial_results/", "page", 200, False),
        ("/usa_research/financial_results/create/", "page", 200, False),
    ]
    exercise(live_server, data, "usa_research", cases)
