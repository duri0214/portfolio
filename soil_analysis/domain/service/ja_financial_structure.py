from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from soil_analysis.domain.dataprovider.ja_financial_statistics import (
    load_ja_fund_structure_statistics,
    load_ja_financial_statistics,
    load_ja_financial_profit_history,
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
            "金融部門（信用事業＋共済事業）",
            [departments_by_key["credit"], departments_by_key["mutual_aid"]],
        )
        economic = cls._aggregate(
            "経済事業（農業関連事業＋生活その他事業）",
            [
                departments_by_key["agriculture_related"],
                departments_by_key["life_other"],
            ],
        )
        farm_guidance = departments_by_key["farm_guidance"]
        agriculture_related = departments_by_key["agriculture_related"]
        total = cls._summarize_values("総合農協全体", source_data["total"])
        department_l_table_rows = cls._build_department_l_table_rows(
            departments_by_key, financial, economic, farm_guidance, total
        )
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
                cls._summarize_profitability(
                    "金融部門（信用事業＋共済事業）", financial
                ),
            ],
        }
        fund_structure = cls._build_fund_structure(load_ja_fund_structure_statistics())
        profit_history = cls._build_profit_history(
            total,
            source_departments,
            source_data["metadata"]["cooperative_count"],
            load_ja_financial_profit_history(),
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
            "fund_structure": fund_structure,
            "financial": financial,
            "economic": economic,
            "farm_guidance": farm_guidance,
            "agriculture_related_analysis": agriculture_related_analysis,
            "department_rows": source_departments,
            "department_l_table_rows": department_l_table_rows,
            "comparison_rows": [financial, economic, farm_guidance],
            "profit_waterfall": cls._build_profit_waterfall(source_departments),
            "profit_history": profit_history,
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
    def _build_profit_waterfall(
        cls, departments: list[dict[str, Any]]
    ) -> dict[str, Any]:
        min_value = Decimal("-1200")
        max_value = Decimal("7000")
        plot_left = Decimal("230")
        plot_width = Decimal("720")
        chart_rows = []

        for index, row in enumerate(departments):
            gross_profit = row["business_gross_profit_oku"]
            business_profit = row["business_profit_oku"]
            gross_x = cls._chart_x(
                gross_profit, min_value, max_value, plot_left, plot_width
            )
            profit_x = cls._chart_x(
                business_profit, min_value, max_value, plot_left, plot_width
            )
            zero_x = cls._chart_x(
                Decimal("0"), min_value, max_value, plot_left, plot_width
            )
            chart_rows.append(
                {
                    "key": row["key"],
                    "label": row["label"],
                    "gross_x": min(gross_x, zero_x),
                    "gross_width": abs(gross_x - zero_x),
                    "expense_x": min(gross_x, profit_x),
                    "expense_width": abs(gross_x - profit_x),
                    "profit_x": profit_x,
                    "bar_y": 68 + index * 51,
                    "gross_is_loss": gross_profit < 0,
                    "is_loss": row["is_loss"],
                }
            )

        ticks = [
            {
                "label": f"{value:,}".replace("-", "−"),
                "x": cls._chart_x(
                    Decimal(value), min_value, max_value, plot_left, plot_width
                ),
                "is_zero": value == 0,
            }
            for value in (-1000, 0, 2000, 4000, 6000)
        ]
        return {"rows": chart_rows, "ticks": ticks, "height": 360}

    @classmethod
    def _build_profit_history(
        cls,
        current_total: dict[str, Any],
        current_departments: list[dict[str, Any]],
        current_cooperative_count: int,
        history_data: dict[str, Any],
    ) -> dict[str, Any]:
        current_departments_by_key = {row["key"]: row for row in current_departments}
        snapshots = []

        for year in (2014, 2023):
            raw = history_data[str(year)]
            if year == 2014:
                total_profit = cls._to_oku(raw["total_business_profit_thousand_yen"])
                department_profits = {
                    key: cls._to_oku(amount)
                    for key, amount in raw[
                        "department_business_profit_thousand_yen"
                    ].items()
                }
                precision = 1
            else:
                total_profit = Decimal(raw["total_business_profit_oku"])
                department_profits = {
                    key: Decimal(amount)
                    for key, amount in raw["department_business_profit_oku"].items()
                }
                precision = 0
            snapshots.append(
                {
                    "year": year,
                    "label": f"{year}年度",
                    "cooperative_count": raw["cooperative_count"],
                    "total_business_profit_oku": total_profit,
                    "department_business_profit_oku": department_profits,
                    "display_precision": precision,
                }
            )

        snapshots.append(
            {
                "year": 2024,
                "label": "2024年度",
                "cooperative_count": current_cooperative_count,
                "total_business_profit_oku": cls._to_oku(
                    current_total["reported_business_profit_thousand_yen"]
                ),
                "department_business_profit_oku": {
                    key: cls._to_oku(row["reported_business_profit_thousand_yen"])
                    for key, row in current_departments_by_key.items()
                },
                "display_precision": 1,
            }
        )

        years = {snapshot["year"]: snapshot for snapshot in snapshots}
        row_definitions = [
            ("total", "総合農協全体"),
            ("credit", current_departments_by_key["credit"]["label"]),
            ("mutual_aid", current_departments_by_key["mutual_aid"]["label"]),
            (
                "agriculture_related",
                current_departments_by_key["agriculture_related"]["label"],
            ),
            ("life_other", current_departments_by_key["life_other"]["label"]),
            ("farm_guidance", current_departments_by_key["farm_guidance"]["label"]),
        ]
        chart_rows = []
        table_rows = []
        min_value = Decimal("-1400")
        max_value = Decimal("2500")
        plot_left = Decimal("270")
        plot_width = Decimal("675")

        for row_index, (key, label) in enumerate(row_definitions):
            values = []
            for year_index, snapshot in enumerate(snapshots):
                if key == "total":
                    value = snapshot["total_business_profit_oku"]
                else:
                    value = snapshot["department_business_profit_oku"][key]
                value_x = cls._chart_x(
                    value, min_value, max_value, plot_left, plot_width
                )
                zero_x = cls._chart_x(
                    Decimal("0"), min_value, max_value, plot_left, plot_width
                )
                values.append(
                    {
                        "year": snapshot["year"],
                        "value_oku": value,
                        "bar_x": min(value_x, zero_x),
                        "bar_width": abs(value_x - zero_x),
                        "label_x": value_x + (6 if value >= 0 else -6),
                        "label_anchor": "start" if value >= 0 else "end",
                        "bar_y": 57 + row_index * 59 + year_index * 14,
                        "is_loss": value < 0,
                        "display_precision": snapshot["display_precision"],
                    }
                )
            table_rows.append(
                {
                    "key": key,
                    "label": label,
                    "is_total": key == "total",
                    "values": values,
                }
            )
            chart_rows.append(
                {
                    "key": key,
                    "label": label,
                    "is_total": key == "total",
                    "label_y": 79 + row_index * 59,
                    "values": values,
                }
            )

        total_2014 = years[2014]["total_business_profit_oku"]
        total_2023 = years[2023]["total_business_profit_oku"]
        total_2024 = years[2024]["total_business_profit_oku"]
        average_2014 = total_2014 / years[2014]["cooperative_count"]
        average_2023 = total_2023 / years[2023]["cooperative_count"]
        average_2024 = total_2024 / years[2024]["cooperative_count"]

        return {
            "years": snapshots,
            "chart_rows": chart_rows,
            "table_rows": table_rows,
            "axis_ticks": [
                {
                    "label": f"{value:,}".replace("-", "−"),
                    "x": cls._chart_x(
                        Decimal(value), min_value, max_value, plot_left, plot_width
                    ),
                    "is_zero": value == 0,
                }
                for value in (-1000, 0, 1000, 2000)
            ],
            "height": 435,
            "annual_change_percent": cls._change_percent(total_2024, total_2023),
            "decade_change_percent": cls._change_percent(total_2024, total_2014),
            "average_2014_oku": average_2014.quantize(Decimal("0.01")),
            "average_2023_oku": average_2023.quantize(Decimal("0.01")),
            "average_2024_oku": average_2024.quantize(Decimal("0.01")),
            "average_annual_change_percent": cls._change_percent(
                average_2024, average_2023
            ),
            "average_decade_change_percent": cls._change_percent(
                average_2024, average_2014
            ),
            "metadata": history_data["metadata"],
        }

    @staticmethod
    def _chart_x(
        value: Decimal,
        min_value: Decimal,
        max_value: Decimal,
        plot_left: Decimal,
        plot_width: Decimal,
    ) -> int:
        position = (
            plot_left + (value - min_value) / (max_value - min_value) * plot_width
        )
        return int(position.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    @staticmethod
    def _change_percent(current: Decimal, previous: Decimal) -> Decimal:
        return ((current - previous) / abs(previous) * 100).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )

    @classmethod
    def _build_fund_structure(cls, source_data: dict[str, Any]) -> dict[str, Any]:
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
        for stage in network_stages:
            stage["outgoing_transfers"] = [
                transfer
                for transfer in network_transfers
                if transfer["from"] == stage["label"]
            ]
            stage["internal_deposits_trillion_yen"] = sum(
                (
                    transfer["amount_trillion_yen"]
                    for transfer in stage["outgoing_transfers"]
                ),
                Decimal("0"),
            )
            stage["assets_after_internal_deposits_trillion_yen"] = (
                stage["operating_assets_trillion_yen"]
                - stage["internal_deposits_trillion_yen"]
            )
        gross_operating_assets = sum(
            (row["operating_assets_trillion_yen"] for row in network_stages),
            Decimal("0"),
        )
        assets_after_internal_deposits = sum(
            (
                row["assets_after_internal_deposits_trillion_yen"]
                for row in network_stages
            ),
            Decimal("0"),
        )
        internal_deposits = sum(
            (row["amount_trillion_yen"] for row in network_transfers), Decimal("0")
        )
        combined_assets = Decimal(network_data["combined_assets_trillion_yen"])

        return {
            "metadata": source_data["metadata"],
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
                "ja_deposit_balance_trillion_yen": Decimal(
                    network_data["ja_deposit_balance_trillion_yen"]
                ),
                "stages": network_stages,
                "transfers": network_transfers,
                "gross_operating_assets_trillion_yen": gross_operating_assets,
                "internal_deposits_trillion_yen": internal_deposits,
                "assets_after_internal_deposits_trillion_yen": assets_after_internal_deposits,
                "combined_assets_trillion_yen": combined_assets,
                "reconciles": (
                    gross_operating_assets - internal_deposits == combined_assets
                    and assets_after_internal_deposits == combined_assets
                ),
            },
            "investment_assets": {
                **investment_data,
                "sources": investment_rows,
            },
        }

    @classmethod
    def _summarize_department(cls, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "key": row["key"],
            **cls._summarize_values(row["label"], row),
        }

    @classmethod
    def _build_department_l_table_rows(
        cls,
        departments_by_key: dict[str, dict[str, Any]],
        financial: dict[str, Any],
        economic: dict[str, Any],
        farm_guidance: dict[str, Any],
        total: dict[str, Any],
    ) -> list[dict[str, Any]]:
        rows = [
            ("credit", "信用事業", "detail", departments_by_key["credit"]),
            ("mutual_aid", "共済事業", "detail", departments_by_key["mutual_aid"]),
            ("financial", "金融部門 小計", "subtotal", financial),
            (
                "agriculture_related",
                "農業関連事業",
                "detail",
                departments_by_key["agriculture_related"],
            ),
            (
                "life_other",
                "生活その他事業",
                "detail",
                departments_by_key["life_other"],
            ),
            ("economic", "経済事業 小計", "subtotal", economic),
            ("farm_guidance", "営農指導事業", "separate", farm_guidance),
            ("total", "総合農協全体", "total", total),
        ]
        scope_labels = {
            "financial": "信用事業＋共済事業",
            "economic": "農業関連事業＋生活その他事業",
        }
        return [
            {
                "key": key,
                "label": label,
                "kind": kind,
                "scope_label": scope_labels.get(key),
                "metrics": {
                    "business_profit": {
                        "value": summary["reported_business_profit_oku"],
                        "is_loss": summary["is_reported_loss"],
                    },
                    "business_revenue": {
                        "value": summary["business_revenue_oku"],
                        "is_loss": False,
                    },
                    "business_gross_profit": {
                        "value": summary["business_gross_profit_oku"],
                        "is_loss": summary["business_gross_profit_thousand_yen"] < 0,
                    },
                },
            }
            for key, label, kind, summary in rows
        ]

    @classmethod
    def _summarize_values(cls, label: str, values: dict[str, Any]) -> dict[str, Any]:
        gross_profit = values["business_gross_profit_thousand_yen"]
        management_expense = values["business_management_expense_thousand_yen"]
        calculated_profit = gross_profit - management_expense
        reported_profit = values["reported_business_profit_thousand_yen"]
        outside_income = values["business_outside_income_thousand_yen"]
        outside_expense = values["business_outside_expense_thousand_yen"]
        calculated_ordinary_profit = reported_profit + outside_income - outside_expense
        reported_ordinary_profit = values["reported_ordinary_profit_thousand_yen"]
        return {
            "label": label,
            "business_revenue_thousand_yen": values["business_revenue_thousand_yen"],
            "business_expense_thousand_yen": values["business_expense_thousand_yen"],
            "business_gross_profit_thousand_yen": gross_profit,
            "business_management_expense_thousand_yen": management_expense,
            "calculated_business_profit_thousand_yen": calculated_profit,
            "reported_business_profit_thousand_yen": reported_profit,
            "business_outside_income_thousand_yen": outside_income,
            "business_outside_expense_thousand_yen": outside_expense,
            "calculated_ordinary_profit_thousand_yen": calculated_ordinary_profit,
            "reported_ordinary_profit_thousand_yen": reported_ordinary_profit,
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
            "business_outside_income_oku": cls._to_oku(outside_income),
            "business_outside_expense_oku": cls._to_oku(outside_expense),
            "calculated_ordinary_profit_oku": cls._to_oku(calculated_ordinary_profit),
            "reported_ordinary_profit_oku": cls._to_oku(reported_ordinary_profit),
            "is_loss": calculated_profit < 0,
            "is_reported_loss": reported_profit < 0,
            "is_calculated_ordinary_loss": calculated_ordinary_profit < 0,
            "is_reported_ordinary_loss": reported_ordinary_profit < 0,
            "display_values_match": cls._to_oku(calculated_profit)
            == cls._to_oku(reported_profit),
            "ordinary_profit_display_values_match": cls._to_oku(
                calculated_ordinary_profit
            )
            == cls._to_oku(reported_ordinary_profit),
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
                "business_outside_income_thousand_yen",
                "business_outside_expense_thousand_yen",
                "reported_ordinary_profit_thousand_yen",
            )
        }
        return cls._summarize_values(label, aggregated_values)

    @staticmethod
    def _to_oku(thousand_yen: int) -> Decimal:
        return (Decimal(thousand_yen) / Decimal(100_000)).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )

    @staticmethod
    def _percentage(numerator: int | Decimal, denominator: int | Decimal) -> Decimal:
        return (Decimal(numerator) / Decimal(denominator) * 100).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
