from datetime import UTC, date, datetime

import pytest
from playwright.sync_api import expect

from securities.models import Company, ReportDocument
from support import exercise


def prepare_app(data, monkeypatch):
    for number, name in ((1, "サンプル商事"), (2, "テスト製造")):
        company = Company.objects.create(
            edinet_code=f"E0000{number}", submitter_name=name
        )
        ReportDocument.objects.create(
            seq_number=number,
            doc_id=f"S100000{number}",
            ordinance_code="010",
            form_code="030000",
            period_start=date(2025, 1, 1),
            period_end=date(2025, 3, 31),
            submit_date_time=datetime(2025, 6, 30, 9, 0, tzinfo=UTC),
            doc_description="有価証券報告書",
            withdrawal_status="0",
            doc_info_edit_status="0",
            disclosure_status="0",
            xbrl_flag=True,
            pdf_flag=True,
            english_doc_flag=False,
            csv_flag=False,
            legal_status=False,
            company=company,
        )
    return {}


def check_document_search(page, context, live_server):
    page.goto(live_server.url + "/securities/")
    search = page.locator("#document-search")
    first = page.locator("[data-report-document]").filter(has_text="サンプル商事")
    second = page.locator("[data-report-document]").filter(has_text="テスト製造")
    expect(first).to_be_visible()
    expect(second).to_be_visible()
    search.fill("e00001")
    expect(first).to_be_visible()
    expect(second).to_be_hidden()
    search.fill("一致しない")
    expect(page.locator("#document-search-empty")).to_be_visible()
    search.clear()
    expect(first).to_be_visible()
    expect(second).to_be_visible()
    first.locator(".report-checkbox").check()
    page.get_by_role("button", name="ダウンロード予約する").click()
    expect(first).to_have_count(0)
    page.get_by_role("link", name="予約済みリスト").click()
    expect(
        page.locator("[data-report-document]").filter(has_text="サンプル商事")
    ).to_be_visible()
    expect(
        page.locator("[data-report-document]").filter(has_text="テスト製造")
    ).to_have_count(0)


@pytest.mark.django_db(transaction=True)
def test_securities_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 書類検索とダウンロード予約を画面操作する。
    - 期待値: 検索対象だけを表示し、選択した書類が予約済み一覧へ移動する。
    """
    data = e2e_data
    cases = [
        ("/securities/", "page", 200, False),
        ("/securities/companies/", "page", 200, False),
        ("/securities/edinet_code_upload/success", "page", 200, False),
        ("/securities/table_view/counting", "page", 200, False),
        ("/securities/edinet_code_upload/upload", "page", 200, False),
    ]
    exercise(
        live_server,
        data,
        "securities",
        cases,
        extra_check=check_document_search,
        django_routes=("sec:download_reserve",),
    )
