from dataclasses import replace

import pytest
from playwright.sync_api import expect

from apache_access.domain.service.dashboard import ApacheAccessDashboardService
from support import exercise


def prepare_app(data, monkeypatch):
    dashboard = replace(ApacheAccessDashboardService.build_sample(), is_sample=False)
    monkeypatch.setattr(ApacheAccessDashboardService, "build_real", lambda: dashboard)
    return {}


def check_dashboard_roles(page, context, live_server, data):
    path = live_server.url + "/apache_access/"
    context.clear_cookies()
    page.goto(path)
    expect(page.get_by_text("公開デモ", exact=True)).to_be_visible()
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.reload()
    expect(page.get_by_text("公開デモ", exact=True)).to_be_visible()
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["admin_session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.reload()
    expect(page.get_by_text("実測データ", exact=True)).to_be_visible()
    expect(
        page.get_by_text("実測データを表示しています（管理者限定）。")
    ).to_be_visible()


@pytest.mark.django_db(transaction=True)
def test_apache_access_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 権限別に画面を開く。
    - 期待値: ゲスト・一般ユーザーはサンプル、管理者は実測表示になる。
    """
    data = e2e_data
    cases = [
        ("/apache_access/", "page", 200, False),
    ]
    exercise(
        live_server,
        data,
        "apache_access",
        cases,
        extra_check=lambda page, context, server: check_dashboard_roles(
            page, context, server, data
        ),
    )
