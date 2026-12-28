import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import skipIf

from django.contrib.auth.models import AnonymousUser
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


@skipIf(sync_playwright is None, "Playwright is not installed")
class RainSimulationBrowserTest(SimpleTestCase):
    def test_repeating_same_request_reloads_and_restores_button(self):
        request = RequestFactory().get("/detail")
        request.user = AnonymousUser()
        context = {
            "area": {
                "prefecture_name": "Origin",
                "japan_map_code": 9,
                "crop_names": ["crop"],
            },
            "simulation_areas": [{"japan_map_code": 11, "prefecture_name": "Target"}],
            "simulation_target": {"japan_map_code": 11, "prefecture_name": "Target"},
            "simulation_price": 100,
            "companies": [],
        }
        html = render_to_string(
            "soil_analysis/prefecture/detail.html", context, request=request
        ).replace(
            "</head>",
            "<style>.d-none{display:none!important}</style>"
            "<script>window.bootstrap={Tab:{getOrCreateInstance:()=>({show:()=>{}})}};</script>"
            "</head>",
        )
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                body = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        with sync_playwright() as playwright:
            executable = Path(playwright.chromium.executable_path)
            if not executable.is_file():
                chrome = shutil.which("chrome") or shutil.which("chromium")
                if not chrome:
                    windows_chrome = Path(
                        "C:/Program Files/Google/Chrome/Application/chrome.exe"
                    )
                    chrome = str(windows_chrome) if windows_chrome.is_file() else None
                if not chrome:
                    self.skipTest("Chromium is not installed")
                executable = Path(chrome)
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                browser = playwright.chromium.launch(
                    executable_path=str(executable), headless=True
                )
                try:
                    page = browser.new_page()
                    base = f"http://127.0.0.1:{server.server_port}"
                    page.route(
                        "**/*",
                        lambda route: (
                            route.continue_()
                            if route.request.url.startswith(base + "/")
                            else route.abort()
                        ),
                    )
                    page.goto(
                        base
                        + "/detail?rain_prefecture=11&normal_price=100#regional-analysis",
                        wait_until="load",
                    )
                    for price in ("100", "96"):
                        page.fill("#normal-price", price)
                        page.evaluate("""document.getElementById('rain-simulation-form')
                               .addEventListener('submit', () => {
                                   sessionStorage.setItem('loading-state', JSON.stringify({
                                       busy: document.getElementById('rain-simulation-submit').getAttribute('aria-busy'),
                                       hidden: document.getElementById('rain-simulation-spinner').classList.contains('d-none')
                                   }));
                               }, {once: true})""")
                        before = len(
                            [url for url in requests if url.startswith("/detail")]
                        )
                        with page.expect_navigation(wait_until="load", timeout=5000):
                            page.locator("#rain-simulation-submit").click()
                        self.assertEqual(
                            len([url for url in requests if url.startswith("/detail")]),
                            before + 1,
                        )
                        self.assertIn(f"normal_price={price}", page.url)
                        self.assertEqual(
                            page.evaluate(
                                "JSON.parse(sessionStorage.getItem('loading-state'))"
                            ),
                            {"busy": "true", "hidden": False},
                        )
                        self.assertTrue(
                            page.locator("#rain-simulation-submit").is_enabled()
                        )
                        self.assertTrue(
                            page.locator("#rain-simulation-spinner").is_hidden()
                        )
                    page.go_back(wait_until="load")
                    self.assertTrue(
                        page.locator("#rain-simulation-submit").is_enabled()
                    )
                    page.fill("#normal-price", "")
                    page.locator("#rain-simulation-submit").click()
                    self.assertTrue(
                        page.locator("#rain-simulation-spinner").is_hidden()
                    )
                    self.assertTrue(
                        page.locator("#rain-simulation-submit").is_enabled()
                    )
                finally:
                    browser.close()
            finally:
                server.shutdown()
                thread.join()
                server.server_close()
