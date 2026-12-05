from django.test import SimpleTestCase
from django.urls import reverse


class LikesMethodTests(SimpleTestCase):
    def test_likes_rejects_get(self):
        """シナリオ:
        - 入力: いいね URL への GET。
        - 処理: URL を取得する。
        - 期待値: GET は許可されず 405 が返る。
        """
        response = self.client.get(reverse("vnm:likes", args=[1]))
        self.assertEqual(response.status_code, 405)
