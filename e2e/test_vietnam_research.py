import pytest
from playwright.sync_api import expect

from support import exercise
from vietnam_research.models import Articles, Market, Symbol, Watchlist


def prepare_app(data, monkeypatch):
    user = data["user"]
    market = Market.objects.create(code="E2E", name="E2E")
    symbol = Symbol.objects.create(code="E2E", name="E2E", market=market)
    watchlist = Watchlist.objects.create(user=user, symbol=symbol)
    Articles.objects.create(user=user, title="記事 E2E", note="テスト本文")
    return {"watchlist": watchlist}


def check_like_toggle(page, context, live_server, data):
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


@pytest.mark.django_db(transaction=True)
def test_vietnam_research_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: いいねを切り替え、権限別の銘柄追加導線を操作する。
    - 期待値: 件数が 0、1、0 と変わり、ゲストは無効、スタッフは追加画面に進める。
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
        extra_check=lambda page, context, server: check_like_toggle(
            page, context, server, data
        ),
        django_routes=("/vietnam_research/likes/1/",),
    )
