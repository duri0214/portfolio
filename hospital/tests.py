from django.test import SimpleTestCase
from django.urls import reverse


class ExportParameterTests(SimpleTestCase):
    def test_exports_require_election_id(self):
        """シナリオ:
        - 入力: 選挙 ID を含まない帳票出力要求。
        - 処理: 請求一覧と投票管理一覧を GET する。
        - 期待値: 両方が 400 と入力不足を返す。
        """
        for name in ("export_billing_list", "export_voting_management_list"):
            with self.subTest(name=name):
                response = self.client.get(reverse(f"hsp:{name}"))
                self.assertEqual(response.status_code, 400)
                self.assertIn(b"Election ID not provided", response.content)
