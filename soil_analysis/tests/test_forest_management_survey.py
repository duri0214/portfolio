import base64
import csv
import io
from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from soil_analysis.models import (
    ForestManagementSurvey,
    ForestManagementSurveyParcel,
    ForestManagementSurveyResponseStatus,
    RokunoheLandRegistry,
)


@override_settings(
    ROKUNOHE_BASIC_AUTH_USERNAME="test-user",
    ROKUNOHE_BASIC_AUTH_PASSWORD="test-password",
)
class ForestManagementSurveyTests(TestCase):
    def setUp(self):
        credentials = base64.b64encode(b"test-user:test-password").decode("ascii")
        self.client.defaults["HTTP_AUTHORIZATION"] = f"Basic {credentials}"
        self.user = get_user_model().objects.create_user(
            "forest-survey-user", password="test-password"
        )
        self.admin = get_user_model().objects.create_superuser(
            "forest-survey-admin", password="test-password"
        )
        self.staff = get_user_model().objects.create_user(
            "forest-survey-staff", password="test-password", is_staff=True
        )
        self.forest = self.create_land(
            "テスト字甲1-3",
            "12.345678, 10.20304",
            "田",
            "山林",
            100,
            120,
        )
        self.farmland_forest = self.create_land(
            "テスト字甲1-43",
            "12.347, 10.205",
            "畑",
            "山林",
            200,
            220,
        )
        self.field = self.create_land(
            "テスト字乙2-25",
            "invalid-coordinate",
            "畑",
            "畑",
            300,
            330,
        )

    @staticmethod
    def create_land(
        address,
        coordinate,
        registered_category,
        current_category,
        registered_area,
        current_area,
    ):
        return RokunoheLandRegistry.objects.create(
            ledger_type="登記簿",
            address=address,
            coordinate=coordinate,
            registered_land_category=registered_category,
            current_land_category=current_category,
            registered_area=registered_area,
            current_area=current_area,
        )

    def create_survey(self, name, lands):
        survey = ForestManagementSurvey.objects.create(
            name=name,
            issuer="六戸町",
            issued_on=date(2026, 4, 1),
            response_deadline=date(2026, 6, 30),
        )
        for land in lands:
            ForestManagementSurveyParcel.objects.create(
                survey=survey,
                land_registry=land,
            )
        survey.capture_area_snapshots()
        return survey

    def test_registration_snapshots_selected_land_and_forest_area(self):
        """シナリオ:
        - 入力: 現況山林2筆と現況畑1筆、山林2筆を選択した調査情報。
        - 処理: 管理者が登録画面から調査を確定する。
        - 期待値: 対象筆の台帳情報、登記/現況面積、分母と分子が保存時点で固定される。
        """
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("soil:forest_management_survey_create"),
            {
                "name": "2026年度 森林意向調査",
                "issuer": "六戸町",
                "issued_on": "2026-04-01",
                "response_deadline": "2026-06-30",
                "target_lands": [self.forest.pk, self.farmland_forest.pk],
            },
        )

        self.assertEqual(response.status_code, 302)
        survey = ForestManagementSurvey.objects.get(name="2026年度 森林意向調査")
        self.assertEqual(survey.issued_on, date(2026, 4, 1))
        self.assertEqual(survey.response_deadline, date(2026, 6, 30))
        self.assertEqual(survey.target_parcel_count, 2)
        self.assertEqual(survey.current_forest_area_snapshot, 340)
        self.assertEqual(survey.selected_current_area_snapshot, 340)
        self.assertEqual(survey.selected_registered_area_snapshot, 300)

        parcel = survey.parcels.get(land_registry=self.farmland_forest)
        self.assertEqual(parcel.address_snapshot, self.farmland_forest.address)
        self.assertEqual(parcel.registered_land_category_snapshot, "畑")
        self.assertEqual(parcel.current_land_category_snapshot, "山林")
        self.assertEqual(parcel.registered_area_snapshot, 200)
        self.assertEqual(parcel.current_area_snapshot, 220)
        self.assertEqual(
            parcel.response_status,
            ForestManagementSurveyResponseStatus.UNANSWERED,
        )

        self.farmland_forest.address = "更新後の住所"
        self.farmland_forest.current_area = 999
        self.farmland_forest.save()
        parcel.refresh_from_db()
        survey.refresh_from_db()
        self.assertEqual(parcel.address_snapshot, "テスト字甲1-43")
        self.assertEqual(parcel.current_area_snapshot, 220)
        self.assertEqual(survey.selected_current_area_snapshot, 340)
        self.assertEqual(survey.current_forest_area_snapshot, 340)

    def test_registration_rejects_two_digit_year(self):
        """シナリオ:
        - 入力: 発行日に2桁年の「26-04-01」を指定する。
        - 処理: 意向調査フォームを検証する。
        - 期待値: 4桁年の YYYY-MM-DD 形式でない日付は受け付けない。
        """
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("soil:forest_management_survey_create"),
            {
                "name": "日付形式テスト",
                "issuer": "六戸町",
                "issued_on": "26-04-01",
                "response_deadline": "2026-06-30",
                "target_lands": [],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "年4桁の YYYY-MM-DD 形式で入力してください")
        self.assertFalse(ForestManagementSurvey.objects.exists())

    def test_edit_preserves_existing_snapshot_and_allows_same_land_in_later_survey(
        self,
    ):
        """シナリオ:
        - 入力: 既存対象の台帳更新後、同じ筆を残し別の筆を追加する編集。
        - 処理: 2026年調査を更新し、同じ土地を2029年調査にも登録する。
        - 期待値: 既存調査の既存スナップショットは保たれ、新規対象と別年度の対象は保存できる。
        """
        survey = self.create_survey("2026年度調査", [self.forest])
        self.forest.current_area = 999
        self.forest.current_land_category = "畑"
        self.forest.save()
        self.client.force_login(self.admin)
        edit_url = reverse("soil:forest_management_survey_update", args=(survey.pk,))

        edit_response = self.client.get(edit_url)

        self.assertEqual(edit_response.status_code, 200)
        self.assertEqual(
            edit_response.context["survey_snapshot_state"],
            {
                "target_parcels": {
                    str(self.forest.pk): {"registered_area": 100, "current_area": 120}
                },
                "initial_target_ids": [str(self.forest.pk)],
                "current_forest_area": 340,
            },
        )
        self.assertContains(edit_response, 'id="survey-snapshot-state"')
        self.assertContains(edit_response, "保存済みの分母を維持します")

        response = self.client.post(
            edit_url,
            {
                "name": survey.name,
                "issuer": survey.issuer,
                "issued_on": "2026-04-01",
                "response_deadline": "2026-06-30",
                "target_lands": [self.forest.pk, self.farmland_forest.pk],
            },
        )

        self.assertEqual(response.status_code, 302)
        existing_parcel = survey.parcels.get(land_registry=self.forest)
        added_parcel = survey.parcels.get(land_registry=self.farmland_forest)
        self.assertEqual(existing_parcel.current_area_snapshot, 120)
        self.assertEqual(added_parcel.current_area_snapshot, 220)
        self.assertEqual(survey.parcels.count(), 2)
        later_survey = self.create_survey("2029年度調査", [self.forest])
        self.assertTrue(later_survey.parcels.filter(land_registry=self.forest).exists())

    def test_duplicate_parcel_is_rejected_within_one_survey(self):
        """シナリオ:
        - 入力: すでに登録済みの対象筆と同じ調査・土地マスタの組み合わせ。
        - 処理: 対象筆の中間レコードを再登録する。
        - 期待値: 同一調査内では一筆を重複登録できない。
        """
        survey = self.create_survey("重複防止調査", [self.forest])

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ForestManagementSurveyParcel.objects.create(
                    survey=survey,
                    land_registry=self.forest,
                )

    def test_target_land_cannot_be_replaced_in_place(self):
        """シナリオ:
        - 入力: 回答記録が紐づく対象筆を別の土地マスタへ差し替える操作。
        - 処理: 既存の中間レコードを更新する。
        - 期待値: 調査時点の回答を別の筆へ移さず、別行での追加を要求する。
        """
        survey = self.create_survey("対象筆維持調査", [self.forest])
        parcel = survey.parcels.get(land_registry=self.forest)
        parcel.response_status = ForestManagementSurveyResponseStatus.ANSWERED
        parcel.response_raw = "回答記録"
        parcel.save(update_fields=("response_status", "response_raw"))
        parcel.land_registry = self.farmland_forest

        with self.assertRaises(ValidationError):
            parcel.save()

        parcel.refresh_from_db()
        self.assertEqual(parcel.land_registry_id, self.forest.pk)
        self.assertEqual(parcel.response_raw, "回答記録")

    def test_survey_pages_require_basic_auth_and_superuser_and_hide_private_data(self):
        """Scenario:
        - Given anonymous, Basic-authenticated, regular, staff, and admin users.
        - When each user requests the registry, survey forms, and survey CSV.
        - Then Basic auth protects every route and Django admin rules still apply.
        """
        survey = self.create_survey("Admin-only survey", [self.forest])
        create_url = reverse("soil:forest_management_survey_create")
        update_url = reverse("soil:forest_management_survey_update", args=(survey.pk,))
        csv_url = reverse("soil:forest_management_survey_csv", args=(survey.pk,))
        registry_url = reverse("soil:rokunohe_land_registry")
        anonymous_client = Client()

        for url in (registry_url, create_url, update_url, csv_url):
            with self.subTest(user="anonymous", url=url):
                response = anonymous_client.get(url)
                self.assertEqual(response.status_code, 401)
                self.assertIn("Basic", response["WWW-Authenticate"])
                self.assertEqual(response["Cache-Control"], "private, no-store")

        invalid_credentials = base64.b64encode(b"incorrect:credentials").decode("ascii")
        invalid_client = Client(HTTP_AUTHORIZATION=f"Basic {invalid_credentials}")
        self.assertEqual(invalid_client.get(registry_url).status_code, 401)

        for url in (create_url, update_url, csv_url):
            with self.subTest(user="basic-authenticated anonymous", url=url):
                self.assertEqual(self.client.get(url).status_code, 302)

        public_response = self.client.get(registry_url)
        self.assertEqual(public_response.status_code, 200)
        self.assertContains(public_response, self.forest.address)
        self.assertNotContains(public_response, survey.name)
        public_filtered_response = self.client.get(registry_url, {"survey": survey.pk})
        self.assertNotContains(public_filtered_response, survey.name)
        self.assertIn(
            self.field.pk,
            {land.pk for land in public_filtered_response.context["registries"]},
        )

        self.client.force_login(self.user)
        for url in (create_url, update_url, csv_url):
            with self.subTest(user="regular", url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
        self.assertNotContains(self.client.get(registry_url), survey.name)

        self.client.force_login(self.staff)
        self.assertEqual(
            self.client.get(
                reverse("admin:soil_analysis_forestmanagementsurvey_add")
            ).status_code,
            403,
        )

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(create_url).status_code, 200)
        self.assertEqual(self.client.get(update_url).status_code, 200)
        self.assertContains(self.client.get(registry_url), survey.name)

    def test_registry_filter_shows_only_survey_targets(self):
        """シナリオ:
        - 入力: 2筆を対象にした調査と対象外の登記簿。
        - 処理: 管理者が既存登記簿一覧を調査で絞り込む。
        - 期待値: 対象筆だけが表示され、対象外の住所は一覧に含まれない。
        """
        survey = self.create_survey("絞り込み調査", [self.forest, self.farmland_forest])
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("soil:rokunohe_land_registry"), {"survey": survey.pk}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {land.pk for land in response.context["registries"]},
            {self.forest.pk, self.farmland_forest.pk},
        )
        self.assertNotContains(response, self.field.address)
        self.assertContains(response, "対象筆: 2 筆")
        self.assertContains(response, "0.030 ha")
        self.assertEqual(
            self.client.get(
                reverse("soil:rokunohe_land_registry"), {"survey": "invalid"}
            ).status_code,
            404,
        )

    def test_registry_list_requires_basic_auth_before_any_survey_is_registered(self):
        """Scenario:
        - Given an empty survey database and configured Basic credentials.
        - When the registry is requested with and without Basic authentication.
        - Then unauthenticated access is denied and authenticated access shows the list.
        """
        registry_url = reverse("soil:rokunohe_land_registry")
        anonymous_response = Client().get(registry_url)
        response = self.client.get(registry_url)

        self.assertEqual(anonymous_response.status_code, 401)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.forest.address)
        self.assertContains(response, "登記地目ごとの集計")
        self.assertContains(
            response,
            "https://www.google.com/maps?q=12.345678%2C%2010.20304",
        )
        self.assertContains(response, "位置未登録")
        self.assertNotContains(
            response,
            "https://www.google.com/maps?q=invalid-coordinate",
        )

    def test_ratio_over_one_hundred_is_shown_but_progress_is_capped(self):
        """シナリオ:
        - 入力: 現況山林全体より大きい現況面積の調査対象筆。
        - 処理: 調査を確定し、管理者が対象調査の一覧を表示する。
        - 期待値: 実際の割合は100%を超えて表示し、進捗バー幅は100%に制限する。
        """
        self.field.current_area = 500
        self.field.save()
        survey = self.create_survey("100%超の調査", [self.field])
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("soil:rokunohe_land_registry"), {"survey": survey.pk}
        )

        self.assertGreater(survey.target_ratio_percent, 100)
        self.assertEqual(response.context["selected_survey_ratio_bar_percent"], 100)
        self.assertContains(response, "147.1%")

    def test_zero_forest_area_has_no_calculated_ratio(self):
        """シナリオ:
        - 入力: 現況山林が0筆で、対象筆だけを選んだ調査。
        - 処理: 面積スナップショットを保存して調査一覧を表示する。
        - 期待値: 割合は計算せず「算出不可」とし、進捗バーを0%にする。
        """
        self.forest.current_land_category = "田"
        self.forest.save()
        self.farmland_forest.current_land_category = "畑"
        self.farmland_forest.save()
        survey = self.create_survey("分母0の調査", [self.field])
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("soil:rokunohe_land_registry"), {"survey": survey.pk}
        )

        self.assertEqual(survey.current_forest_area_snapshot, 0)
        self.assertIsNone(survey.target_ratio_percent)
        self.assertEqual(response.context["selected_survey_ratio_bar_percent"], 0)
        self.assertContains(response, "算出不可")

    def test_csv_contains_only_target_parcels_with_valid_coordinates(self):
        """シナリオ:
        - 入力: 有効座標の対象筆、無効座標の対象筆、対象外の筆。
        - 処理: 管理者が調査のマイマップ用 CSV を取得する。
        - 期待値: 対象かつ有効な座標の行だけが出力される。
        """
        survey = self.create_survey("CSV調査", [self.forest, self.field])
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("soil:forest_management_survey_csv", args=(survey.pk,))
        )
        rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(rows[0], ["地番/名称", "緯度", "経度", "登記面積(㎡)"])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], self.forest.address)
        self.assertEqual(rows[1][1:3], ["12.345678", "10.20304"])
        self.assertNotIn(self.field.address, response.content.decode("utf-8-sig"))

    def test_admin_can_register_survey_and_target_land(self):
        """シナリオ:
        - 入力: 管理画面の調査基本情報と、登記簿から選んだ対象筆。
        - 処理: 管理者が Django admin のインラインから調査を登録する。
        - 期待値: 対象筆が紐づき、台帳情報と面積集計が保存時点で記録される。
        """
        self.client.force_login(self.admin)
        url = reverse("admin:soil_analysis_forestmanagementsurvey_add")
        get_response = self.client.get(url)
        inline_formset = get_response.context["inline_admin_formsets"][0].formset
        prefix = inline_formset.prefix
        data = {
            "name": "admin登録調査",
            "issuer": "六戸町",
            "issued_on": "2026-04-01",
            "response_deadline": "2026-06-30",
            f"{prefix}-TOTAL_FORMS": "1",
            f"{prefix}-INITIAL_FORMS": "0",
            f"{prefix}-MIN_NUM_FORMS": "0",
            f"{prefix}-MAX_NUM_FORMS": "1000",
            f"{prefix}-0-land_registry": str(self.farmland_forest.pk),
            f"{prefix}-0-response_status": "unanswered",
            f"{prefix}-0-response_date": "",
            f"{prefix}-0-response_raw": "",
            f"{prefix}-0-response_data": "",
            f"{prefix}-0-remarks": "",
        }

        response = self.client.post(url, data)

        self.assertEqual(response.status_code, 302)
        survey = ForestManagementSurvey.objects.get(name="admin登録調査")
        parcel = survey.parcels.get(land_registry=self.farmland_forest)
        self.assertEqual(parcel.address_snapshot, self.farmland_forest.address)
        self.assertEqual(parcel.registered_area_snapshot, 200)
        self.assertEqual(survey.current_forest_area_snapshot, 340)
        self.assertEqual(survey.selected_current_area_snapshot, 220)

    def test_registration_form_marks_missing_coordinates_without_creating_link(self):
        """シナリオ:
        - 入力: 正常座標と不正座標を持つ六戸登記簿。
        - 処理: 管理者が意向調査の対象筆選択画面を開く。
        - 期待値: 有効座標だけに Google Maps リンクを付け、不正座標は未登録と表示する。
        """
        self.client.force_login(self.admin)

        response = self.client.get(reverse("soil:forest_management_survey_create"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.forest.coordinate)
        self.assertContains(response, self.farmland_forest.address)
        self.assertContains(response, self.field.address)
        self.assertContains(response, "位置未登録")
        self.assertContains(
            response,
            "https://www.google.com/maps?q=12.345678%2C%2010.20304",
        )
        self.assertNotContains(
            response,
            "https://www.google.com/maps?q=invalid-coordinate",
        )

    def test_response_status_distinguishes_unknown_from_unanswered(self):
        """シナリオ:
        - 入力: 初期状態の対象筆と、不明と回答された対象筆。
        - 処理: 回答状態を保存して再取得する。
        - 期待値: 未回答と「不明」が別の状態として保持される。
        """
        survey = self.create_survey("回答状態調査", [self.forest])
        parcel = survey.parcels.get(land_registry=self.forest)
        parcel.response_status = ForestManagementSurveyResponseStatus.UNKNOWN
        parcel.response_raw = "不明"
        parcel.save(update_fields=("response_status", "response_raw"))

        parcel.refresh_from_db()

        self.assertEqual(parcel.response_status, "unknown")
        self.assertEqual(parcel.response_raw, "不明")
