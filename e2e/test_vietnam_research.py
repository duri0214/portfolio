import pytest
from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from playwright.sync_api import expect

from support import exercise
from vietnam_research.models import Articles, Industry, Market, Symbol, Watchlist


def prepare_app(data, monkeypatch):
    user = data["user"]
    market = Market.objects.create(code="E2E", name="E2E")
    symbol = Symbol.objects.create(code="E2E", name="E2E", market=market)
    new_symbol = Symbol.objects.create(
        code="E2E-NEW", name="画面テスト銘柄", market=market
    )
    for item in (symbol, new_symbol):
        Industry.objects.create(
            symbol=item, recorded_date="2026-01-30", closing_price=100
        )
    watchlist = Watchlist.objects.create(
        user=user,
        symbol=symbol,
        bought_day="2026-01-01",
        stocks_price=100,
        stocks_count=10,
    )
    Articles.objects.create(user=user, title="記事 E2E", note="テスト本文")
    normal_user = get_user_model().objects.create_user(
        "e2e-vietnam-normal", "normal@example.test", "test-password"
    )
    normal_session = SessionStore()
    normal_session["_auth_user_id"] = str(normal_user.pk)
    normal_session["_auth_user_backend"] = "django.contrib.auth.backends.ModelBackend"
    normal_session["_auth_user_hash"] = normal_user.get_session_auth_hash()
    normal_session.save()
    return {
        "normal_session": normal_session,
        "watchlist": watchlist,
        "new_symbol": new_symbol,
    }


def check_like_and_watchlist(page, context, live_server, data):
    page.goto(live_server.url + "/vietnam_research/")
    button = page.get_by_role("button", name="いいね！")
    expect(button).to_contain_text("(0)")
    button.click()
    expect(button).to_contain_text("(1)")
    button.click()
    expect(button).to_contain_text("(0)")
    context.clear_cookies()
    page.goto(live_server.url + "/vietnam_research/watchlist/")
    expect(page.get_by_role("button", name="銘柄追加")).to_be_disabled()
    expect(
        page.get_by_text("ウォッチリストに銘柄が登録されていません。")
    ).to_be_visible()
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
    page.get_by_role("link", name="銘柄追加").click()
    assert "/vietnam_research/watchlist/create/" in page.url
    page.locator("#id_symbol").select_option(str(data["new_symbol"].pk))
    page.locator("#id_bought_day").fill("2026-01-30")
    page.locator("#id_stocks_price").fill("500")
    page.locator("#id_stocks_count").fill("20")
    page.get_by_role("button", name="ウォッチリストに追加").click()
    expect(page.get_by_text("画面テスト銘柄")).to_be_visible()

    new_stock = page.locator(".card").filter(has_text="E2E-NEW")
    new_stock.get_by_role("link", name="編集").click()
    page.locator("#id_stocks_price").fill("700")
    page.get_by_role("button", name="更新する").click()
    new_stock = page.locator(".card").filter(has_text="E2E-NEW")
    expect(new_stock.get_by_text("@700 VND")).to_be_visible()
    new_stock.get_by_role("link", name="編集").click()
    page.get_by_role("link", name="この銘柄を削除する").click()
    expect(page.get_by_role("heading", name="ウォッチリスト削除確認")).to_be_visible()
    page.get_by_role("button", name="削除する").click()
    expect(page.get_by_text("E2E-NEW", exact=True)).to_have_count(0)

    context.clear_cookies()
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["normal_session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.goto(live_server.url + "/vietnam_research/watchlist/")
    expect(page.get_by_role("button", name="銘柄追加")).to_be_disabled()
    response = page.goto(live_server.url + "/vietnam_research/watchlist/create/")
    assert response.status == 403


@pytest.mark.django_db(transaction=True)
def test_vietnam_research_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: いいねとウォッチリストの CRUD を操作し、一般ユーザーから登録画面へアクセスする。
    - 期待値: ゲストには他人の銘柄を表示せず、スタッフは CRUD でき、一般ユーザーは登録を拒否される。
    """
    data = e2e_data
    cases = [
        ("/vietnam_research/", "page", 200, False),
        ("/vietnam_research/market/", "page", 200, False),
        ("/vietnam_research/economy/", "page", 200, False),
        ("/vietnam_research/tools/", "page", 200, False),
        ("/vietnam_research/watchlist/", "page", 200, False),
        ("/vietnam_research/article/create/", "page", 200, False),
        ("/vietnam_research/watchlist/create/", "page", 200, False),
        (
            f"/vietnam_research/watchlist/edit/{data['watchlist'].pk}/",
            "page",
            200,
            False,
        ),
        (
            f"/vietnam_research/watchlist/delete/{data['watchlist'].pk}/",
            "page",
            200,
            False,
        ),
    ]
    exercise(
        live_server,
        data,
        "vietnam_research",
        cases,
        extra_check=lambda page, context, server: check_like_and_watchlist(
            page, context, server, data
        ),
        django_routes=("/vietnam_research/likes/1/",),
    )
