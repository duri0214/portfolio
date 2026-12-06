import pytest

from playwright.sync_api import expect

from home.domain.valueobject.catalog import Catalog
from support import exercise


def check_catalog(page, context, live_server):
    page.goto(live_server.url + "/", wait_until="domcontentloaded")
    image = page.locator("img[src^='/static/']").first
    expect(image).to_be_visible()
    page.wait_for_function("image => image.complete", arg=image.element_handle())
    assert image.evaluate("image => image.naturalWidth > 0")
    for catalog in Catalog.all():
        page.goto(live_server.url + "/", wait_until="domcontentloaded")
        page.locator(f'.card-footer a[href="/{catalog.detail_path}"]').click()
        expect(page).to_have_url(live_server.url + "/" + catalog.detail_path)


@pytest.mark.django_db(transaction=True)
def test_home_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: カタログから各紹介画面へ移動する。
    - 期待値: 画像が読み込まれ、各リンクが対応する紹介画面を開く。
    """
    data = e2e_data
    cases = [
        ("/", "page", 200, False),
    ]

    cases.extend(
        (f"/{catalog.detail_path}", "page", 200, False) for catalog in Catalog.all()
    )
    exercise(
        live_server,
        data,
        "home",
        cases,
        extra_check=check_catalog,
        django_routes=("robots_txt", "sitemap_xml"),
    )
