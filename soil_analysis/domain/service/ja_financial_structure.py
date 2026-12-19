from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from soil_analysis.domain.dataprovider.ja_financial_statistics import (
    load_ja_fund_volume_statistics,
    load_ja_financial_statistics,
)


class JaFinancialStructureService:
    """Build the nationwide JA income structure summary from an e-Stat snapshot."""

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
        total = cls._summarize_values("総合農協全体", source_data["total"])
        fund_volume = cls._build_fund_volume_comparison(
            load_ja_fund_volume_statistics()
        )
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
            "fund_volume": fund_volume,
            "financial": financial,
            "economic": economic,
            "farm_guidance": farm_guidance,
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
    def _build_fund_volume_comparison(
        cls, source_data: dict[str, Any]
    ) -> dict[str, Any]:
        source_rows = source_data["institutions"]
        ja_row = next(row for row in source_rows if row["key"] == "ja_bank")
        ja_amount = Decimal(ja_row["amount_million_yen"])
        maximum_amount = max(Decimal(row["amount_million_yen"]) for row in source_rows)

        comparison_rows = []
        for row in source_rows:
            amount = Decimal(row["amount_million_yen"])
            comparison_rows.append(
                {
                    **row,
                    "is_ja": row["key"] == "ja_bank",
                    "amount_trillion_yen": cls._to_trillion_yen(amount),
                    "bar_width_percent": cls._percentage(amount, maximum_amount),
                    "multiple_of_ja": (amount / ja_amount).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    ),
                }
            )

        megabanks = [row for row in comparison_rows if not row["is_ja"]]
        smallest_megabank = min(megabanks, key=lambda row: row["amount_trillion_yen"])
        return {
            "metadata": source_data["metadata"],
            "comparison_rows": comparison_rows,
            "smallest_megabank": smallest_megabank,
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
    def _percentage(numerator: int | Decimal, denominator: int | Decimal) -> Decimal:
        return (Decimal(numerator) / Decimal(denominator) * 100).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
