import json
from pathlib import Path
from typing import Any


def load_ja_financial_statistics() -> dict[str, Any]:
    """Load the checked-in e-Stat snapshot used by the JA financial report."""
    return _load_snapshot("ja_financial_structure_2024.json")


def load_ja_financial_profit_history() -> dict[str, Any]:
    """Load the historical nationwide JA business profit snapshots."""
    return _load_snapshot("ja_financial_profit_history.json")


def load_ja_fund_structure_statistics() -> dict[str, Any]:
    """Load the checked-in JA network funding structure snapshot."""
    return _load_snapshot("ja_fund_structure_2026.json")


def _load_snapshot(file_name: str) -> dict[str, Any]:
    data_path = Path(__file__).resolve().parents[2] / "data" / file_name
    return json.loads(data_path.read_text(encoding="utf-8"))
