"""HOME の固定条件での描画を CI から検証・確認する。"""

import os
from pathlib import Path

import pytest
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

from support import route_browser_request


@pytest.mark.django_db(transaction=True)
def test_capture_home(live_server):
    """シナリオ:
    - 入力: 固定した画面幅、Bootstrap とテストデータ。
    - 処理: HOME を描画して画像を保存する。
    - 期待値: 画像を保存し、指定された基準画像との差が許容範囲内になる。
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

    baseline_path = os.environ.get("VISUAL_BASELINE")
    if baseline_path:
        with (
            Image.open(baseline_path) as baseline_file,
            Image.open(destination) as actual_file,
        ):
            baseline = baseline_file.convert("RGB")
            actual = actual_file.convert("RGB")
        assert actual.size == baseline.size, "画像サイズが基準と異なります"
        difference = ImageChops.difference(baseline, actual)
        red, green, blue = difference.split()
        max_channel = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        significant = max_channel.point(lambda value: 255 if value > 20 else 0)
        changed_pixels = significant.histogram()[255]
        allowed_pixels = int(actual.width * actual.height * 0.005)
        if changed_pixels > allowed_pixels:
            difference.save(destination.with_name(f"{destination.stem}-diff.png"))
        assert (
            changed_pixels <= allowed_pixels
        ), f"画像差分が許容値を超えました: {changed_pixels} / {allowed_pixels} pixels"
