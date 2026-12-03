from django.test import SimpleTestCase

from ai_agent.domain.service.corporate_candidates import CorporateCandidates


class CorporateCandidatesTest(SimpleTestCase):
    def test_ranking_preserves_missing_candidates_and_does_not_rank_by_size(self):
        """入力: 文脈と属性欠損のある候補。処理: 並び替え。期待値: 語句一致のみ優先し他は元の順を維持する。"""
        candidates = [
            {"number": "small", "business": "", "employees": ""},
            {"number": "large", "business": "製造業", "employees": "9999人"},
            {"number": "matching", "business": "ホームセンター経営", "employees": ""},
        ]
        result = CorporateCandidates.rank(candidates, "法人情報、ホームセンター")
        self.assertEqual(
            [item["number"] for item in result], ["matching", "small", "large"]
        )
        self.assertEqual(result[0]["matched_terms"], ["ホームセンター"])
        self.assertEqual(result[1]["matched_terms"], [])
        self.assertEqual(
            [
                item["number"]
                for item in CorporateCandidates.rank(candidates, "法人情報")
            ],
            ["small", "large", "matching"],
        )
