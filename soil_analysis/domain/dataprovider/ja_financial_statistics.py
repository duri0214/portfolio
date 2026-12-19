import json
from pathlib import Path
from typing import Any


def load_ja_financial_statistics() -> dict[str, Any]:
    """Load the checked-in e-Stat snapshot used by the JA financial report."""
    data_path = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "ja_financial_structure_2024.json"
    )
    return json.loads(data_path.read_text(encoding="utf-8"))
