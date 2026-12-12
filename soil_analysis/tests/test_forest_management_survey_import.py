import base64
import io
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image
from pypdf import PdfWriter

from soil_analysis.domain.service.forest_management_survey_import import (
    ForestManagementSurveyExtractionService,
    SurveyDocumentAnalysisError,
    normalize_four_digit_date,
    suggest_parcel_matches,
)
from soil_analysis.domain.valueobject.forest_management_survey_import import (
    ForestSurveyExtractionCandidate,
    LandRegistryMatchCandidate,
    SurveyFieldCandidate,
    SurveyParcelCandidate,
)
from soil_analysis.forms import ForestSurveyDocumentUploadForm
from soil_analysis.models import ForestManagementSurvey, RokunoheLandRegistry


class ForestSurveyDateCandidateTests(SimpleTestCase):
    def test_normalize_only_one_explicit_valid_four_digit_date(self):
        """シナリオ:
        - 入力: 4桁年の日本語日付、2桁年、無効日付、複数日付。
        - 処理: AI が返した日付候補を正規化する。
        - 期待値: 明示された有効な4桁年だけが YYYY-MM-DD になり、他は未確定になる。
        """
        self.assertEqual(
            normalize_four_digit_date("令和8年 2026年4月1日"), "2026-04-01"
        )
        self.assertEqual(normalize_four_digit_date("2026/4/1"), "2026-04-01")
        self.assertIsNone(normalize_four_digit_date("26-04-01"))
        self.assertIsNone(normalize_four_digit_date("2026年2月30日"))
        self.assertIsNone(normalize_four_digit_date("2026-04-01 と 2026-06-30"))


class ForestSurveyParcelMatchingTests(SimpleTestCase):
    @staticmethod
    def candidate(
        parcel_reference,
        address_hint=None,
        area_square_meters=None,
        area_kind="unknown",
        confidence=0.95,
    ):
        return SurveyParcelCandidate(
            parcel_reference=parcel_reference,
            address_hint=address_hint,
            area_text=None,
            area_square_meters=area_square_meters,
            area_kind=area_kind,
            confidence=confidence,
            evidence="別紙の対象地番欄",
        )

    def test_similar_lot_numbers_require_exact_number_and_address_match(self):
        """シナリオ:
        - 入力: 1-3の地番候補と、1-3、1-43、別字の1-3を含む台帳。
        - 処理: 字名と登記面積を使って候補筆を照合する。
        - 期待値: 1-43を除外し、字名と面積が一致する1-3だけを初期選択する。
        """
        lands = [
            LandRegistryMatchCandidate(1, "六戸町字甲1-3", 100, 120),
            LandRegistryMatchCandidate(2, "六戸町字甲1-43", 100, 120),
            LandRegistryMatchCandidate(3, "六戸町字乙1-3", 100, 120),
        ]

        suggestion = suggest_parcel_matches(
            (self.candidate("甲1-3", "字甲", 100, "registered"),), lands
        )[0]

        self.assertEqual(suggestion.matching_land_ids, (1,))
        self.assertEqual(suggestion.selected_land_id, 1)

    def test_duplicate_lot_number_without_area_or_address_is_not_selected(self):
        """シナリオ:
        - 入力: 複数の字に同じ1-3がある台帳と、1-3だけの抽出候補。
        - 処理: 地番候補を登記簿へ照合する。
        - 期待値: 2筆を候補として表示し、曖昧なため初期選択しない。
        """
        lands = [
            LandRegistryMatchCandidate(1, "六戸町字甲1-3", 100, 120),
            LandRegistryMatchCandidate(2, "六戸町字乙1-3", 200, 220),
        ]

        suggestion = suggest_parcel_matches((self.candidate("1-3"),), lands)[0]

        self.assertEqual(suggestion.matching_land_ids, (1, 2))
        self.assertIsNone(suggestion.selected_land_id)
        self.assertIn("複数筆", suggestion.review_message)

    def test_area_mismatch_and_low_confidence_block_initial_selection(self):
        """シナリオ:
        - 入力: 面積が台帳と異なる候補と、信頼度の低い候補。
        - 処理: 各地番候補を登記簿へ照合する。
        - 期待値: どちらも対象筆を初期選択せず、面積不一致を明示する。
        """
        land = LandRegistryMatchCandidate(1, "六戸町字甲1-3", 100, 120)
        area_mismatch = self.candidate("甲1-3", "字甲", 999, "registered")
        low_confidence = self.candidate("甲1-3", "字甲", confidence=0.4)

        mismatched_suggestion, low_confidence_suggestion = suggest_parcel_matches(
            (area_mismatch, low_confidence), [land]
        )

        self.assertEqual(mismatched_suggestion.area_conflict_land_ids, (1,))
        self.assertIsNone(mismatched_suggestion.selected_land_id)
        self.assertIsNone(low_confidence_suggestion.selected_land_id)


class ForestSurveyDocumentUploadFormTests(SimpleTestCase):
    @staticmethod
    def pdf_bytes(page_count=2):
        writer = PdfWriter()
        for _ in range(page_count):
            writer.add_blank_page(width=100, height=100)
        output = io.BytesIO()
        writer.write(output)
        return output.getvalue()

    @staticmethod
    def png_bytes():
        output = io.BytesIO()
        Image.new("RGB", (2, 2), color="white").save(output, format="PNG")
        return output.getvalue()

    def test_valid_multi_page_pdf_is_accepted_for_explicit_ai_consent(self):
        """シナリオ:
        - 入力: 2ページの PDF と外部 AI 送信への同意。
        - 処理: 通知アップロードフォームを検証する。
        - 期待値: PDF が受理され、解析用 MIME タイプが application/pdf になる。
        """
        upload = SimpleUploadedFile(
            "survey.pdf", self.pdf_bytes(), content_type="application/pdf"
        )
        form = ForestSurveyDocumentUploadForm(
            data={"external_ai_consent": "on"}, files={"document": upload}
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.document_content_type, "application/pdf")

    def test_valid_png_is_accepted(self):
        """シナリオ:
        - 入力: 実データが PNG 形式の小さな画像と外部 AI 送信への同意。
        - 処理: 通知アップロードフォームを検証する。
        - 期待値: PNG が受理され、解析用 MIME タイプが image/png になる。
        """
        form = ForestSurveyDocumentUploadForm(
            data={"external_ai_consent": "on"},
            files={
                "document": SimpleUploadedFile(
                    "notice.png", self.png_bytes(), content_type="image/png"
                )
            },
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.document_content_type, "image/png")

    def test_upload_rejects_missing_consent_and_content_extension_mismatch(self):
        """シナリオ:
        - 入力: 同意のない PDF と、PDF 内容を jpg 名にしたファイル。
        - 処理: 通知アップロードフォームをそれぞれ検証する。
        - 期待値: 同意なしと偽装した拡張子は受け付けない。
        """
        no_consent = ForestSurveyDocumentUploadForm(
            data={},
            files={
                "document": SimpleUploadedFile(
                    "survey.pdf", self.pdf_bytes(), content_type="application/pdf"
                )
            },
        )
        mismatched_file = ForestSurveyDocumentUploadForm(
            data={"external_ai_consent": "on"},
            files={
                "document": SimpleUploadedFile(
                    "survey.jpg", self.pdf_bytes(), content_type="image/jpeg"
                )
            },
        )

        self.assertFalse(no_consent.is_valid())
        self.assertIn("external_ai_consent", no_consent.errors)
        self.assertFalse(mismatched_file.is_valid())
        self.assertIn("document", mismatched_file.errors)

    def test_upload_rejects_unreadable_image_data(self):
        """シナリオ:
        - 入力: PNG 拡張子を持つが画像として読めないファイル。
        - 処理: 通知アップロードフォームを検証する。
        - 期待値: 破損ファイルは AI 解析へ渡す前に拒否される。
        """
        form = ForestSurveyDocumentUploadForm(
            data={"external_ai_consent": "on"},
            files={
                "document": SimpleUploadedFile(
                    "broken.png", b"not an image", content_type="image/png"
                )
            },
        )

        self.assertFalse(form.is_valid())
        self.assertIn("document", form.errors)


class ForestSurveyExtractionServiceTests(SimpleTestCase):
    @staticmethod
    def response_payload():
        field = {
            "value": "2026年4月1日",
            "confidence": 0.95,
            "evidence": "発行日 2026年4月1日",
        }
        return {
            "name": {"value": "2026年度調査", "confidence": 0.95, "evidence": "調査名"},
            "issuer": {"value": "六戸町", "confidence": 0.9, "evidence": "発行元"},
            "issued_on": field,
            "response_deadline": {
                "value": "2026年6月30日",
                "confidence": 0.9,
                "evidence": "回答期限",
            },
            "parcels": [],
        }

    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    @patch(
        "soil_analysis.domain.service.forest_management_survey_import.LlmResponsesService"
    )
    def test_pdf_is_sent_as_inline_input_and_response_storage_is_disabled(
        self, llm_service_class
    ):
        """シナリオ:
        - 入力: PDF の bytes と OpenAI API キー、構造化されたモック応答。
        - 処理: Responses API で資料解析を実行する。
        - 期待値: PDF はインライン送信され、store=False で日付候補が返る。
        """
        service = llm_service_class.return_value
        service.retrieve_answer.return_value = SimpleNamespace(
            answer=json.dumps(self.response_payload(), ensure_ascii=False)
        )

        candidate = ForestManagementSurveyExtractionService().extract_document(
            document_bytes=b"%PDF-test", content_type="application/pdf"
        )

        request = service.retrieve_answer.call_args.args[0]
        uploaded_file = request.input[0]["content"][1]
        self.assertEqual(uploaded_file["type"], "input_file")
        self.assertTrue(
            uploaded_file["file_data"].startswith("data:application/pdf;base64,")
        )
        self.assertFalse(request.store)
        self.assertEqual(candidate.issued_on.value, "2026年4月1日")
        self.assertEqual(candidate.name.value, "2026年度調査")

    @patch.dict("os.environ", {}, clear=True)
    @patch(
        "soil_analysis.domain.service.forest_management_survey_import.LlmResponsesService"
    )
    def test_missing_api_key_fails_without_creating_a_client(self, llm_service_class):
        """シナリオ:
        - 入力: OPENAI_API_KEY が未設定の解析依頼。
        - 処理: AI 抽出サービスを呼び出す。
        - 期待値: 設定不足エラーになり、外部 API クライアントを作らない。
        """
        with self.assertRaisesRegex(
            SurveyDocumentAnalysisError, "サーバーの接続設定を確認してください"
        ):
            ForestManagementSurveyExtractionService().extract_document(
                document_bytes=b"%PDF-test", content_type="application/pdf"
            )

        llm_service_class.assert_not_called()

    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    @patch(
        "soil_analysis.domain.service.forest_management_survey_import.LlmResponsesService"
    )
    def test_png_is_sent_as_a_base64_image_input(self, llm_service_class):
        """シナリオ:
        - 入力: PNG 画像、API キー、構造化された AI 応答。
        - 処理: 画像入力として Responses API に送る。
        - 期待値: input_image に PNG data URL が渡される。
        """
        service = llm_service_class.return_value
        service.retrieve_answer.return_value = SimpleNamespace(
            answer=json.dumps(self.response_payload(), ensure_ascii=False)
        )

        ForestManagementSurveyExtractionService().extract_document(
            document_bytes=b"png-bytes", content_type="image/png"
        )

        request = service.retrieve_answer.call_args.args[0]
        image_input = request.input[0]["content"][1]
        self.assertEqual(image_input["type"], "input_image")
        self.assertTrue(image_input["image_url"].startswith("data:image/png;base64,"))

    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    @patch(
        "soil_analysis.domain.service.forest_management_survey_import.LlmResponsesService"
    )
    def test_unreadable_model_response_returns_a_safe_analysis_error(
        self, llm_service_class
    ):
        """シナリオ:
        - 入力: JSON として読み取れない AI 応答。
        - 処理: 通知抽出結果を構造化データへ変換する。
        - 期待値: 応答内容を画面へ出さず、安全な解析エラーを返す。
        """
        llm_service_class.return_value.retrieve_answer.return_value = SimpleNamespace(
            answer="not-json"
        )

        with self.assertRaisesRegex(
            SurveyDocumentAnalysisError, "検証できませんでした"
        ):
            ForestManagementSurveyExtractionService().extract_document(
                document_bytes=b"%PDF-test", content_type="application/pdf"
            )


@override_settings(
    ROKUNOHE_BASIC_AUTH_USERNAME="test-user",
    ROKUNOHE_BASIC_AUTH_PASSWORD="test-password",
)
class ForestSurveyImportViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(
            "forest-import-admin", password="test-password"
        )
        cls.land = RokunoheLandRegistry.objects.create(
            ledger_type="登記簿",
            address="六戸町字甲1-3",
            coordinate="40.6, 141.3",
            registered_land_category="山林",
            current_land_category="山林",
            registered_area=100,
            current_area=120,
        )

    def setUp(self):
        credentials = base64.b64encode(b"test-user:test-password").decode("ascii")
        self.client = Client(HTTP_AUTHORIZATION=f"Basic {credentials}")
        self.client.force_login(self.admin)
        self.url = reverse("soil:forest_management_survey_create")

    @staticmethod
    def extraction_candidate():
        return ForestSurveyExtractionCandidate(
            name=SurveyFieldCandidate("2026年度調査", 0.95, "調査名 2026年度調査"),
            issuer=SurveyFieldCandidate("六戸町", 0.95, "発行元 六戸町"),
            issued_on=SurveyFieldCandidate("2026年4月1日", 0.95, "発行日 2026年4月1日"),
            response_deadline=SurveyFieldCandidate(
                "2026年6月30日", 0.95, "回答期限 2026年6月30日"
            ),
            parcels=(
                SurveyParcelCandidate(
                    "甲1-3", "字甲", "100 ㎡", 100, "registered", 0.95, "地番 甲1-3"
                ),
            ),
        )

    @staticmethod
    def pdf_upload():
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        output = io.BytesIO()
        writer.write(output)
        return SimpleUploadedFile(
            "notice.pdf", output.getvalue(), content_type="application/pdf"
        )

    @patch(
        "soil_analysis.forest_management_survey_views.ForestManagementSurveyExtractionService"
    )
    def test_import_prefills_review_form_without_saving_until_confirmation(
        self, service_class
    ):
        """シナリオ:
        - 入力: 同意済みの通知 PDF と、地番・日付を含む解析候補。
        - 処理: 解析結果を登録画面に表示し、その後明示的に登録を確定する。
        - 期待値: 解析直後は未保存で、確定 POST 後だけ通常フォーム経由で保存される。
        """
        service_class.return_value.extract_document.return_value = (
            self.extraction_candidate()
        )
        response = self.client.post(
            self.url,
            {
                "action": "extract",
                "external_ai_consent": "on",
                "document": self.pdf_upload(),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "AI の読み取り結果を確認してください")
        self.assertEqual(response.context["form"].initial["issued_on"], "2026-04-01")
        self.assertEqual(
            response.context["form"].initial["response_deadline"], "2026-06-30"
        )
        self.assertEqual(
            response.context["selected_target_land_ids"], {str(self.land.pk)}
        )
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertFalse(ForestManagementSurvey.objects.exists())

        confirmation = self.client.post(
            self.url,
            {
                "action": "save",
                "name": "2026年度調査",
                "issuer": "六戸町",
                "issued_on": "2026-04-01",
                "response_deadline": "2026-06-30",
                "target_lands": [self.land.pk],
            },
        )

        self.assertEqual(confirmation.status_code, 302)
        self.assertTrue(
            ForestManagementSurvey.objects.filter(name="2026年度調査").exists()
        )

    @patch(
        "soil_analysis.forest_management_survey_views.ForestManagementSurveyExtractionService"
    )
    def test_import_requires_consent_and_superuser_access(self, service_class):
        """シナリオ:
        - 入力: 同意を外した解析依頼と、権限のない一般ユーザーの依頼。
        - 処理: それぞれ画像解析エンドポイントへ POST する。
        - 期待値: 同意なしでは解析せず、一般ユーザーは403で拒否される。
        """
        no_consent = self.client.post(
            self.url,
            {"action": "extract", "document": self.pdf_upload()},
        )
        self.assertEqual(no_consent.status_code, 200)
        self.assertIn("external_ai_consent", no_consent.context["upload_form"].errors)
        service_class.return_value.extract_document.assert_not_called()

        regular_user = get_user_model().objects.create_user(
            "forest-import-user", password="test-password"
        )
        self.client.force_login(regular_user)
        denied = self.client.post(
            self.url,
            {
                "action": "extract",
                "external_ai_consent": "on",
                "document": self.pdf_upload(),
            },
        )

        self.assertEqual(denied.status_code, 403)
        service_class.return_value.extract_document.assert_not_called()
