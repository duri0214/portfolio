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
        - 期待値: 金融部門、経済事業、営農指導、全体の計算値と金融構成比が返ること。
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
        self.assertContains(response, "2,701.5億円")
        self.assertContains(response, "-525.9億円")
        self.assertContains(response, "部門別損益計算書（総括版）")
        self.assertContains(response, "000040431613")
        self.assertContains(response, "https://www.e-stat.go.jp/stat-search/files")

    @patch("soil_analysis.views.PrefectureCommercialAreaService.build")
    def test_soil_analysis_home_links_to_the_report(self, build_dashboard):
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
