from django.test import SimpleTestCase

from ai_agent.domain.valueobject.execution_usage import ExecutionUsage


class ExecutionUsageTest(SimpleTestCase):
    """利用量の不変条件と加算を検証する。"""

    def test_add_preserves_missing_and_zero(self):
        """入力: ゼロと未観測を含む利用量。処理: 加算。期待値: 未観測とゼロを区別する。"""
        first = ExecutionUsage(input_tokens=0, requests=1)
        second = ExecutionUsage(input_tokens=2, output_tokens=0)
        self.assertEqual(
            first.add(second).to_dict(),
            {"input_tokens": 2, "output_tokens": 0, "requests": 1},
        )

    def test_invalid_values_are_rejected_and_external_values_filtered(self):
        """入力: 負数・真偽値・有効なゼロ。処理: 生成と外部値の取込。期待値: 不正値を拒否しゼロを残す。"""
        with self.assertRaises(ValueError):
            ExecutionUsage(input_tokens=-1)
        with self.assertRaises(ValueError):
            ExecutionUsage(requests=True)
        self.assertEqual(
            ExecutionUsage.from_mapping(
                {"input_tokens": 0, "requests": True}
            ).to_dict(),
            {"input_tokens": 0},
        )

    def test_stored_usage_distinguishes_missing_from_invalid(self):
        """入力: 旧形式の未観測、ゼロ、不正値。処理: 復元。期待値: 有効値を保持し不正値を拒否する。"""
        self.assertEqual(ExecutionUsage.from_stored(None).to_dict(), {})
        self.assertEqual(
            ExecutionUsage.from_stored({"requests": 0}).to_dict(), {"requests": 0}
        )
        for value in (
            {"requests": -1},
            {"requests": True},
            {"unknown": 1},
            [],
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ExecutionUsage.from_stored(value)
