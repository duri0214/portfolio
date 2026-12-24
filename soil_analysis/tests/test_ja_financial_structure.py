from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from django.urls import reverse

from soil_analysis.domain.service.ja_financial_structure import (
    JaFinancialStructureService,
)


class JaFinancialStructureServiceTests(SimpleTestCase):
    def test_report_aggregates_financial_and_economic_businesses(self):
        """
        シナリオ:
        - 入力: e-Statの2024年度部門別損益スナップショット。
        - 処理: 部門別に事業総利益から事業管理費を差し引き、金融・経済事業を集約する。
        - 期待値: 金融部門、経済事業、営農指導事業、総合農協全体の検算値と金融構成比が返ること。
        """
        report = JaFinancialStructureService.build_report()

        self.assertEqual(
            report["financial"]["calculated_business_profit_thousand_yen"],
            270147685,
        )
        self.assertEqual(
            report["economic"]["calculated_business_profit_thousand_yen"],
            -52593938,
        )
        self.assertEqual(
            report["farm_guidance"]["calculated_business_profit_thousand_yen"],
            -98233439,
        )
        self.assertEqual(
            report["total"]["calculated_business_profit_thousand_yen"],
            119320085,
        )
        self.assertEqual(
            report["financial_gross_profit_share_percent"], Decimal("63.8")
        )
        self.assertEqual(report["total_rounding_difference_thousand_yen"], 142)

    def test_department_l_table_breaks_down_subtotals_and_selected_metrics(self):
        """
        シナリオ:
        - 入力: e-Statの2024年度部門別損益スナップショット。
        - 処理: 金融・経済の小計、営農指導、全体合計をL字表の順に整える。
        - 期待値: 事業利益・事業収益・事業総利益が元データから正しく表示用に集計されること。
        """
        report = JaFinancialStructureService.build_report()

        rows = {row["key"]: row for row in report["department_l_table_rows"]}

        self.assertEqual(
            [row["key"] for row in report["department_l_table_rows"]],
            [
                "credit",
                "mutual_aid",
                "financial",
                "agriculture_related",
                "life_other",
                "economic",
                "farm_guidance",
                "total",
            ],
        )
        self.assertEqual(
            rows["financial"]["metrics"]["business_profit"]["value"],
            Decimal("2701.5"),
        )
        self.assertEqual(
            rows["financial"]["metrics"]["business_revenue"]["value"],
            Decimal("12404.7"),
        )
        self.assertEqual(
            rows["financial"]["metrics"]["business_gross_profit"]["value"],
            Decimal("10121.4"),
        )
        self.assertTrue(rows["economic"]["metrics"]["business_profit"]["is_loss"])
        self.assertEqual(
            rows["economic"]["metrics"]["business_profit"]["value"],
            Decimal("-525.9"),
        )
        self.assertEqual(
            rows["farm_guidance"]["metrics"]["business_gross_profit"]["value"],
            Decimal("-119.5"),
        )
        self.assertEqual(
            rows["total"]["metrics"]["business_profit"]["value"],
            report["total"]["reported_business_profit_oku"],
        )
        self.assertEqual(
            rows["total"]["metrics"]["business_revenue"]["value"],
            Decimal("40827.4"),
        )

    def test_agriculture_revenue_analysis_separates_turnover_from_profit(self):
        """
        シナリオ:
        - 入力: 2024年度全国総合農協の農業関連事業と金融部門の損益スナップショット。
        - 処理: 収益構成比、事業総利益率、管理費の総利益に対する比率を計算する。
        - 期待値: 農業関連事業の大きな収益額と赤字、および金融部門との採算差を確認できること。
        """
        report = JaFinancialStructureService.build_report()
        analysis = report["agriculture_related_analysis"]
        rows = {row["label"]: row for row in analysis["profitability_comparison_rows"]}

        self.assertEqual(analysis["business_revenue_share_percent"], Decimal("50.7"))
        self.assertEqual(
            analysis["business_gross_profit_margin_percent"], Decimal("20.4")
        )
        self.assertEqual(
            analysis["management_expense_to_gross_profit_percent"], Decimal("107.3")
        )
        self.assertEqual(
            rows["農業関連事業"]["business_revenue_oku"], Decimal("20696.8")
        )
        self.assertEqual(rows["農業関連事業"]["business_profit_oku"], Decimal("-305.7"))
        self.assertEqual(
            rows["金融部門（信用事業＋共済事業）"]["business_revenue_oku"],
            Decimal("12404.7"),
        )
        self.assertEqual(
            rows["金融部門（信用事業＋共済事業）"][
                "business_gross_profit_margin_percent"
            ],
            Decimal("81.6"),
        )
        self.assertEqual(
            rows["金融部門（信用事業＋共済事業）"]["business_profit_oku"],
            Decimal("2701.5"),
        )

    def test_ordinary_profit_uses_outside_income_and_expenses(self):
        """
        シナリオ:
        - 入力: e-Statの2024年度部門別損益スナップショット。
        - 処理: 統計表記載の事業利益に事業外収益を加え、事業外費用を差し引く。
        - 期待値: 経常利益の検算値と統計表記載値が億円小数1桁で一致すること。
        """
        report = JaFinancialStructureService.build_report()
        total = report["total"]
        departments = report["department_rows"]
        farm_guidance = next(
            row for row in departments if row["key"] == "farm_guidance"
        )

        self.assertEqual(total["reported_ordinary_profit_thousand_yen"], 192222876)
        self.assertEqual(total["calculated_ordinary_profit_thousand_yen"], 192222869)
        self.assertTrue(total["ordinary_profit_display_values_match"])
        self.assertTrue(
            all(row["ordinary_profit_display_values_match"] for row in departments)
        )
        self.assertEqual(total["reported_ordinary_profit_oku"], Decimal("1922.2"))
        self.assertEqual(
            farm_guidance["reported_ordinary_profit_thousand_yen"], -96096145
        )
        self.assertTrue(farm_guidance["is_reported_ordinary_loss"])

    def test_fund_structure_compares_deposit_share_assets_and_market_investments(self):
        """
        シナリオ:
        - 入力: 2026年9月末を中心とするJAバンク・金融機関の公表値スナップショット。
        - 処理: 個人預貯金シェア、系統内預け金控除後の資産規模、運用資産の範囲を整理する。
        - 期待値: 定義の異なる運用資産を合算せず、JAバンク系統の重複控除額が照合できること。
        """
        report = JaFinancialStructureService.build_report()
        fund_structure = report["fund_structure"]

        shares = {
            row["key"]: row
            for row in fund_structure["personal_deposit_share"]["comparison_rows"]
        }
        self.assertEqual(shares["ja_bank"]["share_percent"], Decimal("9.4"))
        self.assertEqual(shares["mufg"]["share_percent"], Decimal("9.3"))
        self.assertEqual(shares["ja_bank"]["bar_width_percent"], Decimal("94.0"))
        historical_shares = {
            row["key"]: row
            for row in fund_structure["historical_personal_deposit_share"][
                "comparison_rows"
            ]
        }
        self.assertEqual(historical_shares["ja_bank"]["share_percent"], Decimal("10.2"))
        self.assertEqual(historical_shares["mufg"]["share_percent"], Decimal("8.6"))
        self.assertEqual(
            fund_structure["historical_personal_deposit_share"][
                "ja_mufg_difference_percentage_points"
            ],
            Decimal("1.6"),
        )

        assets = fund_structure["asset_scale_comparison"]
        asset_rows = {row["key"]: row for row in assets["comparison_rows"]}
        self.assertEqual(asset_rows["ja_bank"]["amount_trillion_yen"], Decimal("144.0"))
        self.assertEqual(asset_rows["mufg"]["amount_trillion_yen"], Decimal("425.7"))
        self.assertEqual(assets["ja_share_of_mufg_percent"], Decimal("33.8"))

        network = fund_structure["network_flow"]
        self.assertEqual(network["gross_operating_assets_trillion_yen"], Decimal("248"))
        self.assertEqual(network["internal_deposits_trillion_yen"], Decimal("104"))
        self.assertEqual(network["combined_assets_trillion_yen"], Decimal("144"))
        self.assertEqual(
            network["assets_after_internal_deposits_trillion_yen"], Decimal("144")
        )
        self.assertTrue(network["reconciles"])
        self.assertEqual(network["ja_deposit_balance_trillion_yen"], Decimal("106"))
        stage_rows = {row["key"]: row for row in network["stages"]}
        self.assertEqual(
            [
                transfer["amount_trillion_yen"]
                for transfer in stage_rows["ja"]["outgoing_transfers"]
            ],
            [Decimal("57"), Decimal("13")],
        )
        self.assertEqual(
            stage_rows["shinren"]["outgoing_transfers"][0]["amount_trillion_yen"],
            Decimal("34"),
        )
        self.assertEqual(
            [
                stage_rows[key]["internal_deposits_trillion_yen"]
                for key in ("ja", "shinren", "norinchukin")
            ],
            [Decimal("70"), Decimal("34"), Decimal("0")],
        )
        self.assertEqual(
            [
                stage_rows[key]["assets_after_internal_deposits_trillion_yen"]
                for key in ("ja", "shinren", "norinchukin")
            ],
            [Decimal("36"), Decimal("28"), Decimal("80")],
        )
        self.assertEqual(stage_rows["ja"]["full_name"], "農業協同組合")
        self.assertEqual(stage_rows["shinren"]["label"], "JA信連")
        self.assertEqual(stage_rows["shinren"]["full_name"], "信用農業協同組合連合会")
        self.assertEqual(
            stage_rows["shinren"]["organization_count_label"], "31組織を合算"
        )
        self.assertEqual(
            stage_rows["shinren"]["main_counterparty"], "JA（組織間取引が中心）"
        )
        self.assertEqual(
            network["organization_source_url"],
            "https://www.nochubank.or.jp/about/features/",
        )
        self.assertEqual(
            network["role_source_url"],
            "https://org.ja-group.jp/pdf/jafactbook/jafactbook_2026.pdf#page=22",
        )

        investments = fund_structure["investment_assets"]
        investment_rows = {row["key"]: row for row in investments["sources"]}
        self.assertEqual(
            investment_rows["norinchukin"]["amount_trillion_yen"], Decimal("43.5")
        )
        self.assertEqual(
            investment_rows["ja_kyosai"]["amount_trillion_yen"], Decimal("57.0798")
        )


class JaFinancialStructureReportViewTests(SimpleTestCase):
    def test_report_displays_dataset_scope_and_aggregated_results(self):
        """
        シナリオ:
        - 入力: JA収支構造レポートへのHTTP GET。
        - 処理: 固定スナップショットから作った全国集計レポートを表示する。
        - 期待値: 対象年度、組合数、金融・経済の損益、出典情報が表示されること。
        """
        response = self.client.get(reverse("soil:ja_financial_structure"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "JA収支構造分析")
        self.assertContains(response, "2024年度")
        self.assertContains(response, "507組合")
        self.assertContains(response, "1,922.2")
        self.assertContains(response, "2,701.5億円")
        self.assertContains(response, "-525.9億円")
        self.assertContains(response, "部門別損益計算書（総括版）")
        self.assertContains(response, "事業利益から経常利益まで")
        self.assertContains(response, "部門の内訳から全体合計へ")
        self.assertContains(response, "事業収益は取扱高を含む規模で、儲けを示しません")
        self.assertContains(
            response, "事業利益は本業の部門利益で、最終利益ではありません"
        )
        self.assertContains(response, 'data-ja-metric="business_profit"')
        self.assertContains(response, 'data-ja-metric="business_revenue"')
        self.assertContains(response, 'data-ja-metric="business_gross_profit"')
        self.assertContains(response, 'data-ja-row-key="financial"')
        self.assertContains(response, 'data-ja-row-key="economic"')
        self.assertContains(response, 'data-ja-row-key="farm_guidance"')
        self.assertContains(response, 'data-ja-row-key="total"')
        self.assertContains(response, "JAの事業利益を支える柱は金融部門です")
        self.assertContains(response, "事業外収益⑨")
        self.assertContains(response, "事業外費用⑪")
        self.assertContains(response, "経常利益⑬")
        self.assertContains(response, "EBITDAではありません")
        self.assertNotContains(response, "ja-finance-terms")
        self.assertContains(response, 'aria-label="信用事業：銀行に相当"')
        self.assertContains(response, 'aria-label="共済事業：保険に相当"')
        self.assertContains(
            response, 'title="貯金・融資など銀行に相当する金融サービス"'
        )
        self.assertContains(
            response, 'title="共済の仕組みに基づく、保険に相当する保障"'
        )
        self.assertContains(response, "信連・農林中金")
        self.assertContains(response, "https://www.jabank.org/about/sikumi/")
        self.assertContains(
            response, "https://www.ja-kyosai.or.jp/enjoy/find/about_kyosai/"
        )
        self.assertContains(response, "000040431613")
        self.assertContains(
            response,
            'href="https://www.e-stat.go.jp/stat-search/files?layout=datalist&amp;toukei=00500602"',
        )
        self.assertContains(
            response,
            'href="https://www.e-stat.go.jp/stat-search/files?layout=datalist&amp;stat_infid=000040431613',
        )
        self.assertContains(response, "https://www.e-stat.go.jp/stat-search/files")
        self.assertContains(response, "国内個人預貯金シェア")
        self.assertContains(response, "JAバンク")
        self.assertContains(response, "9.4%")
        self.assertContains(response, "9.3%")
        self.assertContains(response, "144.0兆円")
        self.assertContains(response, "425.7兆円")
        self.assertContains(response, "248兆円")
        self.assertContains(response, "104兆円")
        self.assertContains(response, "預け入れる側")
        self.assertContains(response, "JAは個人ではなく農業協同組合です")
        self.assertContains(response, "JAが新しく生み出した資金ではありません")
        self.assertContains(response, "信用農業協同組合連合会（31組織を合算）")
        self.assertContains(response, "JA（組織間取引が中心）")
        self.assertContains(response, "JA・信連などの会員組織")
        self.assertContains(response, "運用資産")
        self.assertContains(response, "13兆円（JAから直接）")
        self.assertContains(response, "資産側の総額なので、47兆円を80兆円に足しません")
        self.assertContains(response, "https://www.nochubank.or.jp/about/features/")
        self.assertContains(
            response,
            "https://org.ja-group.jp/pdf/jafactbook/jafactbook_2026.pdf#page=22",
        )
        self.assertContains(response, "JAバンク系統とMUFGを2つの指標で比較")
        self.assertContains(
            response, "JAグループ全体の連結資産を示す比較ではありません"
        )
        self.assertContains(response, "農林中金では預け金が負債側に計上されます")
        self.assertContains(response, "JA 106−57−13＝36兆円")
        self.assertContains(response, "農林中金は系統内預け金の控除なしで80兆円")
        self.assertContains(response, "合計144兆円です")
        self.assertContains(response, "農林中金の総資産84.3兆円の一部")
        self.assertContains(response, "JA共済連はJAバンク系統の比較範囲外")
        self.assertNotContains(response, "100.6兆円")
        self.assertContains(response, "利用者数や一人ひとりとの取引の深さ")
        self.assertContains(response, "2015年9月末")
        self.assertContains(response, "10.2%")
        self.assertContains(response, "8.6%")
        self.assertContains(response, "1.6ポイント上")
        self.assertContains(response, "cap_results27_04_02.pdf")
        self.assertContains(
            response, "農業関連事業の収益額には「モノの取扱高」も含まれる"
        )
        self.assertContains(response, "20,696.8")
        self.assertContains(response, "50.7%")
        self.assertContains(response, "20.4%")
        self.assertContains(response, "107.3%")
        self.assertContains(response, "12,404.7")
        self.assertContains(response, "10,121.4")
        self.assertContains(response, "81.6%")
        self.assertContains(response, "農業者の減少・高齢化は進んでいます")
        self.assertContains(response, "受託販売は受入販売手数料が収益になります")
        self.assertContains(response, "laws.e-gov.go.jp/law/417M60000200027")

    @patch(
        "soil_analysis.views.MunicipalitySoilMapService.build_prefecture_availability",
        return_value={},
    )
    @patch("soil_analysis.views.PrefectureCommercialAreaService.build")
    def test_soil_analysis_home_links_to_the_report(
        self, build_dashboard, build_soil_availability
    ):
        """
        シナリオ:
        - 入力: 地域ダッシュボードを空データで代替した土壌分析ホーム画面。
        - 処理: 既存レポートと同じホームのボタン群を表示する。
        - 期待値: JA収支構造分析ボタンが新しいレポートURLへつながること。
        """
        build_dashboard.return_value = SimpleNamespace(
            areas=(),
            map_payload={},
            area_count=0,
            land_count=0,
            active_area_count=0,
            risk_area_count=0,
            areas_by_weather_risk=(),
        )

        response = self.client.get(reverse("soil:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "JA収支構造分析")
        self.assertContains(response, reverse("soil:ja_financial_structure"))
