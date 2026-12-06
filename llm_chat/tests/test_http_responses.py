from django.contrib.auth import get_user_model
from django.test import TestCase


class HttpResponseTests(TestCase):
    def test_non_page_responses(self):
        """シナリオ:
        - 入力: 一般ユーザーと管理者による非画面 URL への GET。
        - 処理: POST 専用、権限付き、ファイル取得の URL を取得する。
        - 期待値: 各 URL が許可・拒否・不存在に応じた状態を返す。
        """
        user = get_user_model().objects.create_user(
            "user", password="test", is_staff=True
        )
        admin = get_user_model().objects.create_superuser("admin", password="test")
        cases = (
            ("/llm_chat/sync/", 405, user),
            ("/llm_chat/riddle_admin/upload/", 405, user),
            ("/llm_chat/streaming/result_save/", 405, user),
            ("/llm_chat/clear_chat_logs/", 405, user),
            ("/llm_chat/riddle_admin/sample_csv/", 200, user),
            ("/llm_chat/streaming/", 404, user),
            ("/llm_chat/rokunohe-collection-stats/", 403, user),
            ("/llm_chat/rokunohe-collection-viewer/", 403, user),
            ("/llm_chat/openai-rag-pdfs/upload/", 405, admin),
            ("/llm_chat/openai-rag-pdfs/1/delete/", 405, admin),
            ("/llm_chat/openai-rag-pdfs/collection-delete-all/", 405, admin),
            ("/llm_chat/rokunohe-pdf-download/", 405, admin),
            ("/llm_chat/rokunohe-pdf-single-import/", 405, admin),
            ("/llm_chat/rokunohe-vector-db-reset/", 405, admin),
            ("/llm_chat/openai-rag-pdfs/samples/e2e-missing.pdf/", 404, admin),
        )
        for path, status, actor in cases:
            with self.subTest(path=path):
                self.client.force_login(actor)
                self.assertEqual(self.client.get(path).status_code, status)
