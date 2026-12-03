from unittest.mock import patch

from unittest.mock import MagicMock
from django.core import signing
from django.test import SimpleTestCase, override_settings

from ai_agent.domain.dataprovider.corporate_search import (
    CorporateSearch,
    CorporateSearchError,
)
from ai_agent.due_diligence_views import DueDiligenceForm


@override_settings(HOUJIN_BANGOU_APP_ID="test-id")
class CorporateSearchTests(SimpleTestCase):
    def test_search_returns_identifiable_candidates_and_division(self):
        """入力: 分割された法人情報。処理: 検索。期待値: 法人番号と本店所在地を返す。"""
        xml = b"""<corporations><divideSize>2</divideSize><corporation>
        <corporateNumber>1234567890123</corporateNumber><name>Test Corp</name>
        <prefectureName>Tokyo</prefectureName><cityName>Chiyoda</cityName>
        <streetNumber>1</streetNumber></corporation></corporations>"""
        response = MagicMock(status=200)
        response.read.return_value = xml
        with patch(
            "ai_agent.domain.dataprovider.corporate_search.http.client.HTTPSConnection"
        ) as connection:
            connection.return_value.getresponse.return_value = response
            candidates, divided = CorporateSearch.search("Test")
        self.assertTrue(divided)
        self.assertEqual(candidates[0]["corporate_number"], "1234567890123")
        self.assertEqual(candidates[0]["location"], "TokyoChiyoda1")

    def test_search_failure_does_not_expose_credentials(self):
        """入力: API 通信エラー。処理: 検索。期待値: 認証情報を含まないエラーを返す。"""
        with patch(
            "ai_agent.domain.dataprovider.corporate_search.http.client.HTTPSConnection",
            side_effect=OSError("test-id"),
        ):
            with self.assertRaises(CorporateSearchError) as error:
                CorporateSearch.search("Test")
        self.assertNotIn("test-id", str(error.exception))

    def test_form_requires_signed_candidate(self):
        """入力: 改ざんされた候補と署名済み候補。処理: フォーム検証。期待値: 署名済み候補だけ受け付ける。"""
        candidate = {
            "company": "Test",
            "location": "Tokyo",
            "corporate_number": "1234567890123",
        }
        token = signing.dumps(candidate, salt="due-diligence-candidate")
        self.assertTrue(
            DueDiligenceForm({"candidate": token, "topics": ["法人情報"]}).is_valid()
        )
        self.assertFalse(
            DueDiligenceForm(
                {"candidate": token + "x", "topics": ["法人情報"]}
            ).is_valid()
        )
