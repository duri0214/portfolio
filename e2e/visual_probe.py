"""HOME の固定条件での描画を CI から検証・確認する。"""

import os
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from support import route_browser_request


@pytest.mark.django_db(transaction=True)
def test_capture_home(live_server):
    """シナリオ:
    - 入力: 固定した画面幅、Bootstrap とテストデータ。
    - 処理: HOME を描画して画像を保存する。
    - 期待値: 操作者が CI の描画を確認できる画像が生成される。
    """
    destination = Path(os.environ["VISUAL_PROBE_PATH"])
    destination.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(
                viewport={"width": 1280, "height": 720}, device_scale_factor=1
            )
            page.route(
                "**/*", lambda route: route_browser_request(route, live_server.url)
            )
            page.goto(live_server.url + "/", wait_until="networkidle")
            page.evaluate("document.fonts.ready")
            page.screenshot(path=str(destination), animations="disabled")
        finally:
            browser.close()
