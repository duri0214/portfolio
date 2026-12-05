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
    page.locator(".card-footer a").first.click()
    assert page.url != live_server.url + "/"


@pytest.mark.django_db(transaction=True)
def test_home_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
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
