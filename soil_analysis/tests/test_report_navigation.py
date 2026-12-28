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
        self.assertContains(response, "200万円未満の割合は79.9%から75.6%へ")
        self.assertContains(response, "平均農業所得の推移と所得階層の分布")
        self.assertContains(response, "2007〜2024年")
        self.assertContains(response, "2019 調査体系見直し")
        self.assertContains(response, "市場手数料などが経費に加わり")
        self.assertContains(response, "2022年からは上昇し")
        self.assertContains(response, "2010年代後半（2018年174.1万円）に近い水準")
        self.assertContains(response, "e-Stat：個別経営・全国年次別")
        self.assertContains(response, "200万円以上")
        self.assertContains(response, "個人経営体全体の平均農業所得は169.4万円")
        self.assertContains(response, "主業経営体では494.2万円")
        self.assertContains(
            response, "全体平均が低くなる背景には、準主業・副業的経営体が約8割"
        )
        self.assertContains(response, "準主業・副業的経営体の合計 79.0%")
        self.assertContains(response, "共通目盛り0〜500万円")
        self.assertContains(
            response,
            '令和元年からの調査体系見直し<i class="fas fa-download ms-1" aria-hidden="true"></i>',
        )
        self.assertContains(response, 'target="_blank" rel="noopener noreferrer"')
        self.assertContains(response, "maff.go.jp")
        self.assertContains(response, "農水省：主業経営体の平均農業所得")
