from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class ActionMethodTests(TestCase):
    def test_actions_reject_get(self):
        """シナリオ:
        - 入力: 会派取り込みステップと辞書項目削除の URL。
        - 処理: 管理者として GET する。
        - 期待値: 両方とも GET を許可せず 405 を返す。
        """
        user = get_user_model().objects.create_superuser("admin", password="test")
        self.client.force_login(user)
        for name, args in (
            ("affiliation_import_step", ["00000000-0000-0000-0000-000000000000"]),
            ("reading_support_entry_delete", [1]),
        ):
            with self.subTest(name=name):
                response = self.client.get(reverse(f"kokkai:{name}", args=args))
                self.assertEqual(response.status_code, 405)
