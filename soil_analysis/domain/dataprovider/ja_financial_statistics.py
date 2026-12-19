import json
from pathlib import Path
from typing import Any


def load_ja_financial_statistics() -> dict[str, Any]:
    """Load the checked-in e-Stat snapshot used by the JA financial report."""
    return _load_snapshot("ja_financial_structure_2024.json")


def load_ja_fund_volume_statistics() -> dict[str, Any]:
    """Load the checked-in deposit balance comparison snapshot."""
    return _load_snapshot("ja_fund_volume_comparison_2026.json")


def _load_snapshot(file_name: str) -> dict[str, Any]:
    data_path = Path(__file__).resolve().parents[2] / "data" / file_name
    return json.loads(data_path.read_text(encoding="utf-8"))
