from django.test import SimpleTestCase
from django.urls import reverse


class FacilityFetchMethodTests(SimpleTestCase):
    def test_fetch_rejects_get(self):
        """シナリオ:
        - 入力: 施設取得 URL への GET。
        - 処理: URL を取得する。
        - 期待値: GET は許可されず 405 が返る。
        """
        self.assertEqual(
            self.client.get(reverse("welf:fetch_facilities")).status_code, 405
        )
