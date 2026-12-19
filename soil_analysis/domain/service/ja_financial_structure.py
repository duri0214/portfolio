from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from soil_analysis.domain.dataprovider.ja_financial_statistics import (
    load_ja_fund_structure_statistics,
    load_ja_financial_statistics,
)


class JaFinancialStructureService:
    """Build the nationwide JA income and funding structure report."""

    @classmethod
    def build_report(cls) -> dict[str, Any]:
        source_data = load_ja_financial_statistics()
        source_departments = [
            cls._summarize_department(row) for row in source_data["departments"]
        ]
        departments_by_key = {row["key"]: row for row in source_departments}

        financial = cls._aggregate(
            "金融部門（信用事業 + 共済事業）",
            [departments_by_key["credit"], departments_by_key["mutual_aid"]],
        )
        economic = cls._aggregate(
            "経済事業（農業関連事業 + 生活その他事業）",
            [
                departments_by_key["agriculture_related"],
                departments_by_key["life_other"],
            ],
        )
        farm_guidance = departments_by_key["farm_guidance"]
        agriculture_related = departments_by_key["agriculture_related"]
        total = cls._summarize_values("総合農協全体", source_data["total"])
        agriculture_related_analysis = {
            "department": agriculture_related,
            "business_revenue_share_percent": cls._percentage(
                agriculture_related["business_revenue_thousand_yen"],
                total["business_revenue_thousand_yen"],
            ),
            "business_gross_profit_margin_percent": cls._percentage(
                agriculture_related["business_gross_profit_thousand_yen"],
                agriculture_related["business_revenue_thousand_yen"],
            ),
            "management_expense_to_gross_profit_percent": cls._percentage(
                agriculture_related["business_management_expense_thousand_yen"],
                agriculture_related["business_gross_profit_thousand_yen"],
            ),
            "profitability_comparison_rows": [
                cls._summarize_profitability("農業関連事業", agriculture_related),
                cls._summarize_profitability("金融部門（信用＋共済）", financial),
            ],
        }
        fund_structure = cls._build_fund_structure(load_ja_fund_structure_statistics())
        metadata = {
            **source_data["metadata"],
            "published_at": datetime.fromisoformat(
                source_data["metadata"]["published_at"]
            ),
            "source_downloaded_at": datetime.fromisoformat(
                source_data["metadata"]["source_downloaded_at"]
            ),
            "app_saved_at": datetime.fromisoformat(
                source_data["metadata"]["app_saved_at"]
            ),
        }

        return {
            "metadata": metadata,
            "total": total,
            "fund_structure": fund_structure,
            "financial": financial,
            "economic": economic,
            "farm_guidance": farm_guidance,
            "agriculture_related_analysis": agriculture_related_analysis,
            "department_rows": source_departments,
            "comparison_rows": [financial, economic, farm_guidance],
            "financial_gross_profit_share_percent": cls._percentage(
                financial["business_gross_profit_thousand_yen"],
                total["business_gross_profit_thousand_yen"],
            ),
            "total_rounding_difference_thousand_yen": (
                total["calculated_business_profit_thousand_yen"]
                - total["reported_business_profit_thousand_yen"]
            ),
        }

    @classmethod
    def _summarize_profitability(
        cls, label: str, department: dict[str, Any]
    ) -> dict[str, Any]:
        return {
            "label": label,
            "business_revenue_oku": department["business_revenue_oku"],
            "business_gross_profit_oku": department["business_gross_profit_oku"],
            "business_gross_profit_margin_percent": cls._percentage(
                department["business_gross_profit_thousand_yen"],
                department["business_revenue_thousand_yen"],
            ),
            "business_profit_oku": department["business_profit_oku"],
            "is_loss": department["is_loss"],
        }

    @classmethod
    def _build_fund_structure(cls, source_data: dict[str, Any]) -> dict[str, Any]:
        ja_deposit_balance = {
            **source_data["ja_deposit_balance"],
            "amount_trillion_yen": cls._to_trillion_yen(
                Decimal(source_data["ja_deposit_balance"]["amount_million_yen"])
            ),
        }

        share_data = source_data["personal_deposit_share"]
        personal_share_rows = [
            {
                **row,
                "share_percent": Decimal(row["share_percent"]),
                "bar_width_percent": cls._percentage(
                    Decimal(row["share_percent"]), Decimal("10.0")
                ),
            }
            for row in share_data["institutions"]
        ]
        personal_share_by_key = {row["key"]: row for row in personal_share_rows}

        historical_share_data = source_data["historical_personal_deposit_share"]
        historical_share_rows = [
            {**row, "share_percent": Decimal(row["share_percent"])}
            for row in historical_share_data["institutions"]
        ]
        historical_share_by_key = {row["key"]: row for row in historical_share_rows}

        asset_data = source_data["asset_scale_comparison"]
        asset_rows = [
            {
                **row,
                "amount_trillion_yen": Decimal(row["amount_trillion_yen"]),
            }
            for row in asset_data["institutions"]
        ]
        asset_rows_by_key = {row["key"]: row for row in asset_rows}
        maximum_asset_amount = max(row["amount_trillion_yen"] for row in asset_rows)
        for row in asset_rows:
            row["bar_width_percent"] = cls._percentage(
                row["amount_trillion_yen"], maximum_asset_amount
            )

        investment_data = source_data["investment_assets"]
        investment_rows = [
            {
                **row,
                "amount_trillion_yen": Decimal(row["amount_trillion_yen"]),
                "total_assets_trillion_yen": Decimal(row["total_assets_trillion_yen"]),
            }
            for row in investment_data["sources"]
        ]
        investment_total = sum(
            (row["amount_trillion_yen"] for row in investment_rows), Decimal("0")
        )

        network_data = source_data["network_flow"]
        network_stages = [
            {
                **row,
                "operating_assets_trillion_yen": Decimal(
                    row["operating_assets_trillion_yen"]
                ),
            }
            for row in network_data["stages"]
        ]
        network_transfers = [
            {**row, "amount_trillion_yen": Decimal(row["amount_trillion_yen"])}
            for row in network_data["transfers"]
        ]
        gross_operating_assets = sum(
            (row["operating_assets_trillion_yen"] for row in network_stages),
            Decimal("0"),
        )
        internal_deposits = sum(
            (row["amount_trillion_yen"] for row in network_transfers), Decimal("0")
        )
        combined_assets = Decimal(network_data["combined_assets_trillion_yen"])

        return {
            "metadata": source_data["metadata"],
            "ja_deposit_balance": ja_deposit_balance,
            "personal_deposit_share": {
                **share_data,
                "total_trillion_yen": Decimal(share_data["total_trillion_yen"]),
                "comparison_rows": personal_share_rows,
                "ja_share_percent": personal_share_by_key["ja_bank"]["share_percent"],
                "mufg_share_percent": personal_share_by_key["mufg"]["share_percent"],
                "ja_mufg_difference_percentage_points": (
                    personal_share_by_key["ja_bank"]["share_percent"]
                    - personal_share_by_key["mufg"]["share_percent"]
                ),
            },
            "historical_personal_deposit_share": {
                **historical_share_data,
                "total_trillion_yen": Decimal(
                    historical_share_data["total_trillion_yen"]
                ),
                "comparison_rows": historical_share_rows,
                "ja_share_percent": historical_share_by_key["ja_bank"]["share_percent"],
                "mufg_share_percent": historical_share_by_key["mufg"]["share_percent"],
                "ja_mufg_difference_percentage_points": (
                    historical_share_by_key["ja_bank"]["share_percent"]
                    - historical_share_by_key["mufg"]["share_percent"]
                ),
            },
            "asset_scale_comparison": {
                **asset_data,
                "comparison_rows": asset_rows,
                "ja_share_of_mufg_percent": cls._percentage(
                    asset_rows_by_key["ja_bank"]["amount_trillion_yen"],
                    asset_rows_by_key["mufg"]["amount_trillion_yen"],
                ),
            },
            "network_flow": {
                **network_data,
                "member_deposits_trillion_yen": Decimal(
                    network_data["member_deposits_trillion_yen"]
                ),
                "stages": network_stages,
                "transfers": network_transfers,
                "gross_operating_assets_trillion_yen": gross_operating_assets,
                "internal_deposits_trillion_yen": internal_deposits,
                "combined_assets_trillion_yen": combined_assets,
                "reconciles": gross_operating_assets - internal_deposits
                == combined_assets,
            },
            "investment_assets": {
                **investment_data,
                "sources": investment_rows,
                "combined_reference_trillion_yen": cls._to_tenth_trillion_yen(
                    investment_total
                ),
            },
        }

    @classmethod
    def _summarize_department(cls, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "key": row["key"],
            **cls._summarize_values(row["label"], row),
        }

    @classmethod
    def _summarize_values(cls, label: str, values: dict[str, Any]) -> dict[str, Any]:
        gross_profit = values["business_gross_profit_thousand_yen"]
        management_expense = values["business_management_expense_thousand_yen"]
        calculated_profit = gross_profit - management_expense
        reported_profit = values["reported_business_profit_thousand_yen"]
        return {
            "label": label,
            "business_revenue_thousand_yen": values["business_revenue_thousand_yen"],
            "business_expense_thousand_yen": values["business_expense_thousand_yen"],
            "business_gross_profit_thousand_yen": gross_profit,
            "business_management_expense_thousand_yen": management_expense,
            "calculated_business_profit_thousand_yen": calculated_profit,
            "reported_business_profit_thousand_yen": reported_profit,
            "business_revenue_oku": cls._to_oku(
                values["business_revenue_thousand_yen"]
            ),
            "business_expense_oku": cls._to_oku(
                values["business_expense_thousand_yen"]
            ),
            "business_gross_profit_oku": cls._to_oku(gross_profit),
            "business_management_expense_oku": cls._to_oku(management_expense),
            "business_profit_oku": cls._to_oku(calculated_profit),
            "reported_business_profit_oku": cls._to_oku(reported_profit),
            "is_loss": calculated_profit < 0,
        }

    @classmethod
    def _aggregate(
        cls, label: str, departments: list[dict[str, Any]]
    ) -> dict[str, Any]:
        aggregated_values = {
            field: sum(row[field] for row in departments)
            for field in (
                "business_revenue_thousand_yen",
                "business_expense_thousand_yen",
                "business_gross_profit_thousand_yen",
                "business_management_expense_thousand_yen",
                "reported_business_profit_thousand_yen",
            )
        }
        return cls._summarize_values(label, aggregated_values)

    @staticmethod
    def _to_oku(thousand_yen: int) -> Decimal:
        return (Decimal(thousand_yen) / Decimal(100_000)).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )

    @staticmethod
    def _to_trillion_yen(million_yen: Decimal) -> Decimal:
        return (million_yen / Decimal(1_000_000)).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )

    @staticmethod
    def _to_tenth_trillion_yen(trillion_yen: Decimal) -> Decimal:
        return trillion_yen.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)

    @staticmethod
    def _percentage(numerator: int | Decimal, denominator: int | Decimal) -> Decimal:
        return (Decimal(numerator) / Decimal(denominator) * 100).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
