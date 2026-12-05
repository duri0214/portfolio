from django.contrib.auth import get_user_model
from django.test import TestCase

from soil_analysis.models import JmaArea, JmaPrefecture


class HttpResponseTests(TestCase):
    def test_non_page_responses(self):
        """シナリオ:
        - 入力: 一般ユーザー・管理者と固定した地域・インポートデータ。
        - 処理: 非画面 URL に GET する。
        - 期待値: 各 URL が所定の状態を返す。
        """
        user = get_user_model().objects.create_user(
            "user", password="test", is_staff=True
        )
        admin = get_user_model().objects.create_superuser("admin", password="test")
        area = JmaArea.objects.create(code="01", name="E2E")
        prefecture = JmaPrefecture.objects.create(code="02", name="E2E", jma_area=area)
        self.client.force_login(user)
        session = self.client.session
        session["chemical_import_session"] = {
            "rows": [
                {
                    "row_data": {"land_name": "E2E", "row_number": 1},
                    "selected_ledger_id": None,
                    "status": "pending",
                }
            ],
            "total_rows": 1,
        }
        session.save()
        cases = (
            ("/soil_analysis/land/geocode/address", 405),
            ("/soil_analysis/land/geocode/coordinate", 405),
            ("/soil_analysis/hardness/generate_csv", 405),
            ("/soil_analysis/hardness/delete_all", 405),
            ("/soil_analysis/chemical/delete_all/", 405),
            ("/soil_analysis/land-ledger/create-ajax/", 200),
            ("/soil_analysis/prefectures/", 200),
            (f"/soil_analysis/prefecture/{prefecture.pk}/cities", 200),
            ("/soil_analysis/chemical/association/field_row/1", 404),
            ("/soil_analysis/soil-map/municipality/invalid", 404),
        )
        for path, status in cases:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, status)
        self.client.force_login(admin)
        for path in (
            "/soil_analysis/soil-map/imports/00000000-0000-0000-0000-000000000000/step",
            "/soil_analysis/soil-map/municipality-areas/recalculate",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 405)
