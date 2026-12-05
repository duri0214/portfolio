import pytest

from support import exercise
from vietnam_research.models import Market, Symbol, Watchlist


def prepare_app(data, monkeypatch):
    user = data["user"]
    market = Market.objects.create(code="E2E", name="E2E")
    symbol = Symbol.objects.create(code="E2E", name="E2E", market=market)
    watchlist = Watchlist.objects.create(user=user, symbol=symbol)
    return {"watchlist": watchlist}


@pytest.mark.django_db(transaction=True)
def test_vietnam_research_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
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
        django_routes=("/vietnam_research/likes/1/",),
    )
