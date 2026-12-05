from django.test import SimpleTestCase
from django.urls import reverse


class CallbackTests(SimpleTestCase):
    def test_callback_rejects_get(self):
        """シナリオ:
        - 入力: LINE コールバック URL への GET。
        - 処理: URL を取得する。
        - 期待値: GET は許可されず、405 が返る。
        """
        self.assertEqual(self.client.get(reverse("bot:callback")).status_code, 405)
