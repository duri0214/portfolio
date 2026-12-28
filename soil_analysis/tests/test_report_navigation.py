from django.test import SimpleTestCase
from django.urls import resolve, reverse


class ReportNavigationTests(SimpleTestCase):
    def test_index_links_to_each_report(self):
        """シナリオ:
        - 入力: レポート一覧。
        - 処理: 一覧を表示する。
        - 期待値: ４件の各レポートへ到達できること。
        """
        response = self.client.get(reverse("soil:reports"))
        for name in (
            "agricultural_income_report",
            "farmland_risk",
            "forest_business_report",
            "ja_financial_structure",
        ):
            self.assertContains(response, reverse(f"soil:{name}"))
            self.assertEqual(resolve(reverse(f"soil:{name}")).url_name, name)

    def test_income_report_explains_limits(self):
        """シナリオ:
        - 入力: 所得レポート。
        - 処理: レポートを表示する。
        - 期待値: 判断できない理由と出典が表示されること。
        """
        response = self.client.get(reverse("soil:agricultural_income_report"))
        self.assertContains(response, "農業所得階層別構成比の年次推移")
        self.assertContains(
            response, "2007〜2018年は農業所得200万円未満が各年7割以上でした。"
        )
        self.assertContains(
            response, "e-Statで確認できる農業所得額別の構成表は2018年までです。"
        )
        self.assertContains(
            response,
            "2019年以降も平均農業所得や主副業別の経営体数は公表されています",
        )
        self.assertContains(response, "平均農業所得の推移と所得階層の分布")
        self.assertContains(response, "2007〜2024年")
        self.assertContains(response, "2019 調査体系見直し")
        self.assertContains(
            response, "グレーの破線は主業・準主業・副業的経営体を含む全体平均"
        )
        self.assertContains(response, "緑の実線は主業経営体平均")
        self.assertContains(response, "市場手数料などが経費に加わり")
        self.assertContains(response, "名目 +42% の伸びも物価調整後は約 +25%")
        self.assertContains(response, "2022年に362.9万円まで低下")
        self.assertContains(response, "収入の伸びが費用を上回り所得回復")
        self.assertContains(response, "e-Stat・個別経営（平成16〜30年）")
        self.assertContains(response, "200万円以上")
        self.assertContains(response, "個人経営体全体の平均農業所得は169.4万円")
        self.assertContains(response, "主業経営体では494.2万円")
        self.assertContains(response, "個人経営体では主業が約2割")
        self.assertContains(
            response, "主副業の構成比は所得階層の割合とは別の指標です。"
        )
        self.assertContains(
            response, "全体平均が低くなる背景には、準主業・副業的経営体が約8割"
        )
        self.assertContains(response, "準主業・副業的経営体の合計 79.0%")
        self.assertContains(response, "共通目盛り0〜800万円")
        self.assertContains(response, "所得は購買力と農産物価格も合わせて読む")
        self.assertContains(response, "全体平均と主業平均は対象が違う")
        self.assertContains(response, "fa-download")
        self.assertContains(response, "fa-external-link-alt")
        self.assertNotRegex(
            response.content.decode(),
            r'fa-download[^>]*></i>\s*<i class="fas fa-external-link-alt',
        )
        self.assertContains(response, 'target="_blank" rel="noopener noreferrer"')
        self.assertContains(response, "maff.go.jp")
        self.assertContains(response, "農水省・所得推移（2007〜2014年）")
        self.assertContains(response, "e-Stat：2024年の主副業別経営体数")
