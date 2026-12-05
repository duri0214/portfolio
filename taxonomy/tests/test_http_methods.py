from django.test import SimpleTestCase
from django.urls import reverse


class CandidateActionMethodsTests(SimpleTestCase):
    def test_candidate_actions_reject_get(self):
        """シナリオ:
        - 入力: 候補生成・承認・却下の各 URL。
        - 処理: 各 URL に GET する。
        - 期待値: 変更操作は GET を許可せず 405 を返す。
        """
        for name, args in (
            ("llm_candidate_generation_job_step", [1]),
            ("llm_candidate_approve", [1]),
            ("llm_candidate_reject", [1]),
            ("llm_candidate_approve_all", []),
            ("llm_candidate_reject_all", []),
        ):
            with self.subTest(name=name):
                response = self.client.get(reverse(f"txo:{name}", args=args))
                self.assertEqual(response.status_code, 405)
