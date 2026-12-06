from datetime import datetime, timezone
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from vietnam_research.models import (
    Articles,
    Likes,
    ExchangeRate,
    Symbol,
    Market,
    Industry,
    Watchlist,
)


class TestView(TestCase):
    def setUp(self):
        # Patch external RSS access so tests never hit the network
        self._rss_patcher = patch(
            "vietnam_research.domain.service.market.MarketRetrievalService.rss_feed",
            return_value={
                "entries": [],
                "feed": {
                    "updated": datetime.now(timezone.utc).strftime(
                        "%Y/%m/%d %H:%M:%S %z"
                    )
                },
            },
        )
        self._rss_patcher.start()

        self.password_plane = "<PASSWORD>"
        self.user = User.objects.create_user(
            id=1, username="john_doe", email="user@example.com"
        )
        self.user.set_password(self.password_plane)
        self.user.save()
        self.article = Articles.objects.create(
            id=1, title="Hello", note="How are you", user=self.user
        )

        ExchangeRate.objects.create(
            base_cur_code="JPY",
            dest_cur_code="VND",
            rate=170.55,
        )

        # セッションデータに予算と単価を設定
        session = self.client.session
        session["budget"] = 10000  # Or some sensible default
        session["unit_price"] = 5000  # Or some sensible default
        session.save()

    def tearDown(self):
        # stop patchers
        self._rss_patcher.stop()

    def login_as_staff(self):
        """ウォッチリスト管理を行うスタッフユーザーでログインする。"""
        self.user.is_staff = True
        self.user.save(update_fields=["is_staff"])
        self.client.force_login(self.user)

    def test_show_index_page_without_budget_and_unit_price(self):
        """
        セッションに予算と単価が設定されていない場合でも、indexページが正常に表示される
        """
        # セッションから予算と単価を削除
        session = self.client.session
        del session["budget"]
        del session["unit_price"]
        session.save()

        # ログインしていない場合
        response = self.client.get(reverse("vnm:index"))
        self.assertEqual(200, response.status_code)

        # ログインしている場合
        logged_in = self.client.login(
            username=self.user.username, password=self.password_plane
        )
        self.assertTrue(logged_in)

        response = self.client.get(reverse("vnm:index"))
        self.assertEqual(200, response.status_code)
        self.assertContains(
            response, f'<i class="fas fa-user"></i> {self.user.username}さん', html=True
        )

        # ログアウト後
        self.client.logout()
        response = self.client.get(reverse("vnm:index"))
        self.assertEqual(200, response.status_code)

    def test_redirect_to_login_page(self):
        """
        ログインしていない場合、保護された記事作成ページに遷移しようとするとログインページにリダイレクトする
        """
        response = self.client.get(reverse("vnm:article_create"))
        self.assertRedirects(
            response, "/accounts/login/?next=/vietnam_research/article/create/"
        )

    def test_login_form_keeps_next_redirect_field(self):
        """
        シナリオ:
        - 入力: shopping の決済確認画面を next に指定してログイン画面を開く。
        - 処理: ログインフォームを表示する。
        - 期待値: 共通ログインテンプレートで、POST 時に失われないよう hidden input に next が保持されること。
        """
        response = self.client.get("/accounts/login/?next=/shopping/payment/confirm/1/")

        self.assertEqual(200, response.status_code)
        self.assertTemplateUsed(response, "shared/login.html")
        self.assertContains(
            response,
            '<input type="hidden" name="next" value="/shopping/payment/confirm/1/">',
            html=True,
        )

    def test_login_page_selects_app_from_next_in_header_dropdown(self):
        """
        シナリオ:
        - 入力: bank と gmarker のページを next に指定してログイン画面を開く。
        - 処理: 共通ヘッダーのアプリ選択ドロップダウンを描画する。
        - 期待値: ログイン画面自身ではなく、ログイン後に戻るアプリが選択状態になること。
        """
        bank_response = self.client.get("/accounts/login/?next=/bank/accounts/")
        gmarker_response = self.client.get(
            "/accounts/login/?next=/gmarker/coord/create/"
        )

        self.assertContains(
            bank_response,
            '<option value="/bank/" selected>BANK</option>',
            html=True,
        )
        self.assertContains(
            gmarker_response,
            '<option value="/gmarker/" selected>GMARKER</option>',
            html=True,
        )

    def test_shared_header_does_not_show_unimplemented_search_form(self):
        """
        シナリオ:
        - 入力: 非ログイン状態で vnm のトップページを表示する。
        - 処理: 共通ヘッダーを描画する。
        - 期待値: 未実装の検索入力と検索ボタンが表示されないこと。
        """
        response = self.client.get(reverse("vnm:index"))

        self.assertNotContains(response, 'type="search"')
        self.assertNotContains(response, "Search")

    def test_login_redirects_to_next_after_success(self):
        """
        シナリオ:
        - 入力: shopping の決済確認画面を next に指定したログインPOST。
        - 処理: 正しいユーザー名とパスワードでログインする。
        - 期待値: 既定の vnm:index ではなく、指定された next へリダイレクトすること。
        """
        response = self.client.post(
            "/accounts/login/?next=/shopping/payment/confirm/1/",
            data={"username": self.user.username, "password": self.password_plane},
        )

        self.assertRedirects(
            response,
            "/shopping/payment/confirm/1/",
            fetch_redirect_response=False,
        )

    def test_login_without_next_keeps_default_redirect(self):
        """
        シナリオ:
        - 入力: next を指定しないログインPOST。
        - 処理: 正しいユーザー名とパスワードでログインする。
        - 期待値: 従来どおり既定の vnm:index へリダイレクトすること。
        """
        response = self.client.post(
            reverse("login"),
            data={"username": self.user.username, "password": self.password_plane},
        )

        self.assertRedirects(response, reverse("vnm:index"))

    def test_unsafe_login_next_falls_back_to_default_redirect(self):
        """
        シナリオ:
        - 入力: 外部URLを next に指定したログインPOST。
        - 処理: 正しいユーザー名とパスワードでログインする。
        - 期待値: 外部URLへ遷移せず、Django標準の安全判定で既定ページへ戻ること。
        """
        response = self.client.post(
            "/accounts/login/?next=https://example.com/",
            data={"username": self.user.username, "password": self.password_plane},
        )

        self.assertRedirects(response, reverse("vnm:index"))

    def test_shared_header_login_link_keeps_current_page_as_next(self):
        """
        シナリオ:
        - 入力: 非ログイン状態で vnm のトップページを表示する。
        - 処理: 共通ヘッダーのLOGINリンクを描画する。
        - 期待値: 現在ページが next として付与され、ログイン後に元ページへ戻れること。
        """
        response = self.client.get(reverse("vnm:index"))
        content = response.content.decode("utf-8")

        self.assertContains(
            response, '<i class="fas fa-user"></i> ゲストさん', html=True
        )
        self.assertIn('href="/accounts/login/?next=', content)
        self.assertIn("vietnam_research", content)

    def test_shared_header_logout_form_keeps_current_page_as_next(self):
        """
        シナリオ:
        - 入力: ログイン状態で vnm のトップページを表示する。
        - 処理: 共通ヘッダーのLOGOUTフォームを描画する。
        - 期待値: 現在ページが next として付与され、ログアウト後に元ページへ戻れること。
        """
        logged_in = self.client.login(
            username=self.user.username, password=self.password_plane
        )
        self.assertTrue(logged_in)

        response = self.client.get(reverse("vnm:index"))

        self.assertContains(
            response,
            '<input type="hidden" name="next" value="/vietnam_research/">',
            html=True,
        )

    def test_logout_redirects_to_next_after_success(self):
        """
        シナリオ:
        - 入力: shopping の決済確認画面を next に指定したログアウトPOST。
        - 処理: ログイン済みユーザーでログアウトする。
        - 期待値: 既定の vnm:index ではなく、指定された next へリダイレクトすること。
        """
        logged_in = self.client.login(
            username=self.user.username, password=self.password_plane
        )
        self.assertTrue(logged_in)

        response = self.client.post(
            reverse("logout"), data={"next": "/shopping/payment/confirm/1/"}
        )

        self.assertRedirects(
            response,
            "/shopping/payment/confirm/1/",
            fetch_redirect_response=False,
        )

    def test_unsafe_logout_next_falls_back_to_default_redirect(self):
        """
        シナリオ:
        - 入力: 外部URLを next に指定したログアウトPOST。
        - 処理: ログイン済みユーザーでログアウトする。
        - 期待値: 外部URLへ遷移せず、既定ページへ戻ること。
        """
        logged_in = self.client.login(
            username=self.user.username, password=self.password_plane
        )
        self.assertTrue(logged_in)

        response = self.client.post(
            reverse("logout"), data={"next": "https://example.com/"}
        )

        self.assertRedirects(response, reverse("vnm:index"))

    def test_can_navigate_to_article_create_page(self):
        """
        ログインしている場合、保護されている記事作成ページに遷移できる
        """
        logged_in = self.client.login(
            username=self.user.username, password=self.password_plane
        )
        self.assertTrue(logged_in)
        response = self.client.get(reverse("vnm:article_create"))
        self.assertTemplateUsed(response, "vietnam_research/articles/create.html")

    def test_can_create_likes(self):
        logged_in = self.client.login(
            username=self.user.username, password=self.password_plane
        )
        self.assertTrue(logged_in)

        # create 3 users
        usernames = ["user1", "user2", "user3"]
        [
            User.objects.create_user(username=x).set_password(self.password_plane)
            for x in usernames
        ]

        # already got 'likes' from 3 users
        [
            Likes.objects.create(
                articles=self.article, user=User.objects.get(username=x)
            )
            for x in usernames
        ]
        self.assertEqual(3, Likes.objects.filter(articles=self.article).count())

        # post 'likes' then the count should be 4
        response = self.client.post(
            reverse("vnm:likes", kwargs={"article_id": self.article.pk})
        )
        self.assertEqual(200, response.status_code)
        self.assertEqual(4, Likes.objects.filter(articles=self.article).count())

    def test_can_not_create_likes_because_the_article_not_exist(self):
        logged_in = self.client.login(
            username=self.user.username, password=self.password_plane
        )
        self.assertTrue(logged_in)

        # 存在しない記事IDを指定してPOSTリクエストを送信
        response = self.client.post(reverse("vnm:likes", kwargs={"article_id": 999}))

        # 例外が発生し、エラーとなることを確認
        self.assertEqual(400, response.status_code)
        self.assertIn(
            "存在しない記事へのリクエストがありました", response.content.decode("utf-8")
        )

    def test_cannot_create_likes_without_login(self):
        """
        ログインしていない場合、いいね！リクエストは 401 を返す
        """
        self.client.logout()
        response = self.client.post(
            reverse("vnm:likes", kwargs={"article_id": self.article.pk})
        )
        self.assertEqual(401, response.status_code)
        self.assertJSONEqual(response.content, {"error": "login_required"})

    def test_watchlist_create_view_get(self):
        """
        ログインしている場合、ウォッチリスト登録ページが表示される
        """
        import datetime

        self.login_as_staff()
        response = self.client.get(reverse("vnm:watchlist_create"))
        self.assertEqual(200, response.status_code)
        self.assertTemplateUsed(response, "vietnam_research/watchlist/create.html")
        # 初期値が今日であることを検証
        form = response.context["form"]
        self.assertEqual(form.fields["bought_day"].initial, datetime.date.today())

    def test_watchlist_register_redirects_to_watchlist(self):
        """
        ウォッチリスト登録後、ウォッチリストページにリダイレクトすることを検証
        """
        self.login_as_staff()
        market = Market.objects.create(name="HOSE")
        symbol = Symbol.objects.create(
            code="VNM_REG", name="Vina-milk_REG", market=market
        )
        data = {
            "symbol": symbol.id,
            "bought_day": "2024-03-28",
            "stocks_price": 70000,
            "stocks_count": 100,
        }
        response = self.client.post(reverse("vnm:watchlist_create"), data=data)
        self.assertRedirects(response, reverse("vnm:watchlist"))

    def test_watchlist_edit_redirects_to_watchlist(self):
        """
        ウォッチリスト編集後、ウォッチリストページにリダイレクトすることを検証
        """
        self.login_as_staff()
        market = Market.objects.create(name="HOSE_EDIT")
        symbol = Symbol.objects.create(code="FPT_EDIT", name="FPT_EDIT", market=market)
        watchlist = Watchlist.objects.create(
            user=self.user,
            symbol=symbol,
            bought_day="2024-03-28",
            stocks_price=90000,
            stocks_count=100,
        )
        data = {
            "symbol": symbol.id,
            "bought_day": "2024-03-29",
            "stocks_price": 95000,
            "stocks_count": 100,
        }
        response = self.client.post(
            reverse("vnm:watchlist_edit", kwargs={"pk": watchlist.pk}), data=data
        )
        self.assertRedirects(response, reverse("vnm:watchlist"))

    def test_watchlist_duplicate_registration_fails(self):
        """
        同じ銘柄を二重に登録できないことを検証
        """
        self.login_as_staff()
        market = Market.objects.create(name="HOSE_DUP")
        symbol = Symbol.objects.create(
            code="VNM_DUP", name="Vina-milk_DUP", market=market
        )

        # 1回目の登録
        data = {
            "symbol": symbol.id,
            "bought_day": "2024-03-28",
            "stocks_price": 70000,
            "stocks_count": 100,
        }
        response = self.client.post(reverse("vnm:watchlist_create"), data=data)
        self.assertRedirects(response, reverse("vnm:watchlist"))
        self.assertEqual(
            Watchlist.objects.filter(user=self.user, symbol=symbol).count(), 1
        )

        # 2回目の登録（重複）
        response = self.client.post(reverse("vnm:watchlist_create"), data=data)

        # 重複が許されないため、リダイレクトせずにフォーム再表示（エラーメッセージ付き）になることを検証
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response, "この銘柄はすでにウォッチリストに登録されています。"
        )

    def test_stock_tools_min_fee_badge(self):
        """
        株式ツールのシミュレーターで最低手数料が適用された場合にバッジが表示されることを検証
        """
        # 1. 最低手数料が適用されるケース (少額)
        # 予算 10,000円, 単価 50,000VND -> 購入口数少
        # 2.2% が 1,320,000VND を下回るような設定
        data = {"budget": 10000, "unit_price": 50000}
        self.client.post(reverse("vnm:tools"), data=data)
        response = self.client.get(reverse("vnm:tools"))
        self.assertEqual(200, response.status_code)
        self.assertContains(response, "最低手数料適用")

        # 2. 最低手数料が適用されないケース (高額)
        # 予算 10,000,000円 -> 約定代金が大きくなり 2.2% > 1,320,000VND になる
        data = {"budget": 10000000, "unit_price": 50000}
        self.client.post(reverse("vnm:tools"), data=data)
        response = self.client.get(reverse("vnm:tools"))
        self.assertEqual(200, response.status_code)
        self.assertNotContains(response, "最低手数料適用")

    def test_watchlist_delete_view(self):
        """
        ウォッチリストの削除機能が正常に動作することを検証
        """
        self.login_as_staff()
        market = Market.objects.create(name="HOSE_DEL")
        symbol = Symbol.objects.create(code="FPT_DEL", name="FPT_DEL", market=market)
        watchlist = Watchlist.objects.create(
            user=self.user,
            symbol=symbol,
            bought_day="2024-03-28",
            stocks_price=90000,
            stocks_count=100,
        )

        # 削除確認ページの表示
        response = self.client.get(
            reverse("vnm:watchlist_delete", kwargs={"pk": watchlist.pk})
        )
        self.assertEqual(200, response.status_code)
        self.assertTemplateUsed(
            response, "vietnam_research/watchlist/delete_confirm.html"
        )
        self.assertContains(response, "FPT_DEL")

        # 削除実行
        response = self.client.post(
            reverse("vnm:watchlist_delete", kwargs={"pk": watchlist.pk})
        )
        self.assertRedirects(response, reverse("vnm:watchlist"))
        self.assertFalse(Watchlist.objects.filter(pk=watchlist.pk).exists())

    def test_watchlist_delete_permission(self):
        """
        他人のウォッチリストを削除できないことを検証
        """
        # 他人を作成
        other_user = User.objects.create_user(username="other", password="password")
        market = Market.objects.create(name="HOSE_P")
        symbol = Symbol.objects.create(code="FPT_P", name="FPT_P", market=market)
        watchlist = Watchlist.objects.create(
            user=other_user,
            symbol=symbol,
            bought_day="2024-03-28",
            stocks_price=90000,
            stocks_count=100,
        )

        # 自分としてログイン
        self.login_as_staff()

        # 他人のウォッチリスト削除を試みる
        response = self.client.get(
            reverse("vnm:watchlist_delete", kwargs={"pk": watchlist.pk})
        )
        self.assertEqual(404, response.status_code)
        response = self.client.get(
            reverse("vnm:watchlist_edit", kwargs={"pk": watchlist.pk})
        )
        self.assertEqual(404, response.status_code)

        response = self.client.post(
            reverse("vnm:watchlist_delete", kwargs={"pk": watchlist.pk})
        )
        self.assertEqual(404, response.status_code)
        response = self.client.post(
            reverse("vnm:watchlist_edit", kwargs={"pk": watchlist.pk}),
            data={"symbol": symbol.pk, "stocks_price": 1},
        )
        self.assertEqual(404, response.status_code)
        self.assertTrue(Watchlist.objects.filter(pk=watchlist.pk).exists())

    def test_watchlist_management_requires_staff(self):
        """シナリオ:
        - 入力: ログイン済みの一般ユーザーと本人のウォッチリスト。
        - 処理: 登録・編集・削除 URL へ GET と POST でアクセスする。
        - 期待値: 各操作は 403 となり、登録件数と元データが維持される。
        """
        market = Market.objects.create(name="HOSE_STAFF_ONLY")
        symbol = Symbol.objects.create(
            code="FPT_STAFF", name="FPT_STAFF_ONLY", market=market
        )
        watchlist = Watchlist.objects.create(user=self.user, symbol=symbol)
        self.client.force_login(self.user)
        targets = [
            (reverse("vnm:watchlist_create"), {"symbol": symbol.pk}),
            (
                reverse("vnm:watchlist_edit", kwargs={"pk": watchlist.pk}),
                {"symbol": symbol.pk},
            ),
            (
                reverse("vnm:watchlist_delete", kwargs={"pk": watchlist.pk}),
                {},
            ),
        ]
        for url, data in targets:
            for method in (self.client.get, self.client.post):
                with self.subTest(url=url, method=method.__name__):
                    self.assertEqual(method(url, data=data).status_code, 403)
        self.client.logout()
        self.assertEqual(
            self.client.get(reverse("vnm:watchlist_create")).status_code, 302
        )
        self.assertEqual(Watchlist.objects.count(), 1)
        watchlist.refresh_from_db()
        self.assertEqual(watchlist.symbol_id, symbol.pk)

    def test_watchlist_page_only_shows_authenticated_users_stocks(self):
        """シナリオ:
        - 入力: 2 ユーザーが同じ市場の別銘柄を保有する。
        - 処理: 一般ユーザーとゲストでウォッチリスト画面を開く。
        - 期待値: ログインユーザーには本人の銘柄だけ、ゲストには保有銘柄が表示されない。
        """
        other_user = User.objects.create_user(username="watchlist_other")
        market = Market.objects.create(name="HOSE_ISOLATION")
        symbols = [
            Symbol.objects.create(code="OWN", name="本人銘柄", market=market),
            Symbol.objects.create(code="OTHER", name="他人銘柄", market=market),
        ]
        for symbol in symbols:
            Industry.objects.create(
                symbol=symbol, recorded_date="2026-01-30", closing_price=100
            )
        Watchlist.objects.create(user=self.user, symbol=symbols[0], stocks_price=100)
        Watchlist.objects.create(user=other_user, symbol=symbols[1], stocks_price=100)

        self.client.force_login(self.user)
        response = self.client.get(reverse("vnm:watchlist"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "OWN")
        self.assertNotContains(response, "OTHER")

        self.client.logout()
        response = self.client.get(reverse("vnm:watchlist"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "OWN")
        self.assertNotContains(response, "OTHER")
