import pytest
from playwright.sync_api import expect

from support import exercise


def check_account_registration(page, context, live_server):
    page.goto(live_server.url + "/bank/accounts/")
    page.get_by_label("口座名").fill("画面テスト口座")
    page.get_by_label("金融機関コード").fill("0005")
    page.get_by_label("店番").fill("123")
    page.get_by_label("口座番号").fill("1234567")
    page.get_by_role("button", name="口座登録", exact=True).click()
    expect(page.get_by_text("画面テスト口座", exact=True)).to_be_visible()
    expect(page.get_by_text("0005 / 123-1234567")).to_be_visible()
    page.get_by_role("tab", name="CSVで登録").click()
    csv_panel = page.locator("#csv-panel")
    expect(csv_panel).to_be_visible()
    csv_panel.locator('input[type="file"]').set_input_files(
        {
            "name": "accounts.csv",
            "mimeType": "text/csv",
            "buffer": b"name,financial_code,branch_code,account_number\nCSV E2E,0005,456,7654321\n",
        }
    )
    csv_panel.get_by_role("button", name="CSV登録").click()
    expect(page.get_by_text("CSV E2E", exact=True)).to_be_visible()
    expect(page.get_by_text("0005 / 456-7654321")).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_bank_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 手入力と CSV タブから口座を登録する。
    - 期待値: 両方の口座が一覧に表示される。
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
        extra_check=check_account_registration,
        # bank/tests.py の削除 GET とサンプル CSV のテストで確認する。
        django_routes=("bank:mufg_deposit_delete", "bank:bank_account_sample_csv"),
    )
