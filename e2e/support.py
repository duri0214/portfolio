from pathlib import Path
from urllib.parse import urlparse

from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.test import Client
from django.urls import Resolver404, URLResolver, get_resolver, resolve, reverse
from playwright.sync_api import expect, sync_playwright


def prepare():
    user = get_user_model().objects.create_user(
        "e2e", "e2e@example.test", "test-password", is_staff=True
    )
    admin = get_user_model().objects.create_superuser(
        "e2e-admin", "admin@example.test", "test-password"
    )
    admin_session = SessionStore()
    admin_session["_auth_user_id"] = str(admin.pk)
    admin_session["_auth_user_backend"] = "django.contrib.auth.backends.ModelBackend"
    admin_session["_auth_user_hash"] = admin.get_session_auth_hash()
    admin_session.save()
    session = SessionStore()
    session["_auth_user_id"] = str(user.pk)
    session["_auth_user_backend"] = "django.contrib.auth.backends.ModelBackend"
    session["_auth_user_hash"] = user.get_session_auth_hash()
    session.save()
    return {"user": user, "session": session, "admin_session": admin_session}


def url_owner(route):
    first = route.lstrip("/").split("/", 1)[0]
    if first in ("", "about", "robots.txt", "sitemap.xml"):
        return "home"
    if first == "media":
        return "video_cue"
    return first


def url_patterns(items, prefix=""):
    for pattern in items:
        route = prefix + str(pattern.pattern)
        if isinstance(pattern, URLResolver):
            if route != "admin/":
                yield from url_patterns(pattern.url_patterns, route)
        else:
            yield route


def exercise(live_server, data, app, cases, extra_check=None, django_routes=()):
    """画面はブラウザ、非画面の HTTP 応答は Django クライアントで確認する。"""
    # 引数を含む URL は具体的なパス、それ以外は URL 名で明示する。
    django_covered = {
        resolve(item if item.startswith("/") else reverse(item)).route
        for item in django_routes
    }
    visited = set()
    failures = []

    def record(url):
        try:
            visited.add(resolve(urlparse(url).path).route)
        except Resolver404:
            pass

    client = Client()
    for path, mode, expected, admin in cases:
        if mode != "request":
            continue
        session = data["admin_session"] if admin else data["session"]
        client.cookies["sessionid"] = session.session_key
        response = client.get(path)
        record(path)
        if response.status_code != expected:
            failures.append(f"{path}: expected {expected}, got {response.status_code}")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context()
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        page = None
        try:
            page = context.new_page()
            page.on(
                "response",
                lambda response: (
                    record(response.url)
                    if response.request.is_navigation_request()
                    else None
                ),
            )
            page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(live_server.url)
                    else route.abort()
                ),
            )
            for path, mode, expected, admin in cases:
                if mode != "page":
                    continue
                session = data["admin_session"] if admin else data["session"]
                context.add_cookies(
                    [
                        {
                            "name": "sessionid",
                            "value": session.session_key,
                            "url": live_server.url,
                        }
                    ]
                )
                if mode == "page":
                    response = page.goto(
                        live_server.url + path, wait_until="domcontentloaded"
                    )
                    if response is None or response.status != expected:
                        failures.append(
                            f"{path}: expected {expected}, got {response.status if response else 'no response'}"
                        )
                        continue
                    if (
                        urlparse(response.url).path
                        != urlparse(live_server.url + path).path
                    ):
                        failures.append(f"{path}: redirected to {response.url}")
                    if "text/html" not in response.headers.get("content-type", ""):
                        failures.append(f"{path}: expected HTML")
                    expect(page.locator("body")).to_be_visible()
                    if not page.locator("body").inner_text().strip():
                        failures.append(f"{path}: empty page")
            if extra_check is not None:
                extra_check(page, context, live_server)
            missing = (
                {
                    route
                    for route in url_patterns(get_resolver().url_patterns)
                    if url_owner(route) == app
                }
                - visited
                - django_covered
            )
            if missing:
                failures.append(f"URL patterns missing: {sorted(missing)}")
            assert not failures, "\n".join(failures)
        except Exception:
            Path("test-results").mkdir(exist_ok=True)
            try:
                if page is not None:
                    page.screenshot(path=f"test-results/{app}.png")
            finally:
                context.tracing.stop(path=f"test-results/{app}.zip")
            raise
        else:
            context.tracing.stop()
        finally:
            browser.close()
