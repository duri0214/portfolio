import pytest

from support import exercise


@pytest.mark.django_db(transaction=True)
def test_bank_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/bank/", "page", 200, False),
        ("/bank/accounts/", "page", 200, False),
        ("/bank/analysis/mufg-living-cost/", "page", 200, False),
        ("/bank/analysis/mufg-category-monthly/", "page", 200, False),
        ("/bank/upload/mufg-deposit/", "page", 200, False),
    ]
    exercise(
        live_server,
        data,
        "bank",
        cases,
        # bank/tests.py の削除 GET とサンプル CSV のテストで確認する。
        django_routes=("bank:mufg_deposit_delete", "bank:bank_account_sample_csv"),
    )
