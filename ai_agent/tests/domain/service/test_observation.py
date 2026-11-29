from types import SimpleNamespace
from unittest import TestCase

from ai_agent.domain.service.observation import ObservationService


class ObservationServiceTest(TestCase):
    """実行ごとの登録Toolと観測結果から評価指標を計算する。"""

    def test_usage_and_success_use_distinct_denominators(self):
        """入力: 登録変更と複数呼出。処理: 集計。期待値: 各分母と未観測が区別される。"""
        records = [
            SimpleNamespace(
                registered_tools=["a", "b"],
                calls=[
                    {"name": "a", "succeeded": True},
                    {"name": "a", "succeeded": None},
                ],
            ),
            SimpleNamespace(
                registered_tools=["b"],
                calls=[
                    {"name": "b", "succeeded": False},
                ],
            ),
        ]
        rows = {row["name"]: row for row in ObservationService.summarize(records)}
        self.assertEqual(rows["a"]["usage"], 100)
        self.assertEqual(rows["a"]["share"], 66.7)
        self.assertEqual(rows["a"]["success"], 100)
        self.assertEqual(rows["b"]["usage"], 50)
        self.assertEqual(rows["b"]["success"], 0)

    def test_unused_tool_has_no_call_or_success_rate(self):
        """入力: Tool未使用。処理: 集計。期待値: 使用率0と分母ゼロを区別する。"""
        records = [SimpleNamespace(registered_tools=["a"], calls=[])]
        row = ObservationService.summarize(records)[0]
        self.assertEqual(row["usage"], 0)
        self.assertIsNone(row["share"])
        self.assertIsNone(row["success"])
