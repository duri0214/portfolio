from unittest import TestCase
from unittest.mock import Mock, patch

import requests

from lib.llm.prototype.semantic_kawaii_and_taste_service import (
    SemanticKawaiiAndTasteService,
)


class TestFetchTweets(TestCase):
    def setUp(self):
        self.service = SemanticKawaiiAndTasteService.__new__(
            SemanticKawaiiAndTasteService
        )
        self.service.bearer_token = "test-token"

    @patch("lib.llm.prototype.semantic_kawaii_and_taste_service.requests.get")
    def test_returns_cleaned_japanese_tweets(self, get):
        """日本語と英語の投稿を取得し、日本語だけを整形して返す。"""
        get.return_value.json.return_value = {
            "data": [
                {"lang": "ja", "text": "かわいい @user https://example.com"},
                {"lang": "en", "text": "cute"},
            ]
        }

        result = self.service.fetch_tweets("query", "kawaii")

        self.assertEqual(result.category, "kawaii")
        self.assertEqual([tweet.text for tweet in result.tweets], ["かわいい"])
        get.assert_called_once_with(
            "https://api.twitter.com/2/tweets/search/recent",
            headers={"Authorization": "Bearer test-token"},
            params={"query": "query", "tweet.fields": "text,lang", "max_results": 10},
            timeout=30,
        )

    @patch("lib.llm.prototype.semantic_kawaii_and_taste_service.requests.get")
    def test_empty_response_returns_empty_collection(self, get):
        """投稿のない検索結果を処理し、空のコレクションを返す。"""
        get.return_value.json.return_value = {}

        result = self.service.fetch_tweets("query", "kawaii")

        self.assertEqual(result.tweets, [])

    @patch("lib.llm.prototype.semantic_kawaii_and_taste_service.requests.get")
    def test_rate_limit_is_logged_and_raised(self, get):
        """429 とリセット時刻を受け取り、制限を記録して例外を再送出する。"""
        response = Mock(status_code=429, headers={"x-rate-limit-reset": "0"})
        get.return_value.raise_for_status.side_effect = requests.HTTPError(
            response=response
        )

        with self.assertLogs(
            "lib.llm.prototype.semantic_kawaii_and_taste_service", level="ERROR"
        ) as logs:
            with self.assertRaises(requests.HTTPError):
                self.service.fetch_tweets("query", "kawaii")

        self.assertIn("Rate limit exceeded for kawaii", logs.output[0])

    @patch("lib.llm.prototype.semantic_kawaii_and_taste_service.requests.get")
    def test_other_http_error_is_raised(self, get):
        """認証エラーを受け取り、空の検索結果にせず例外を再送出する。"""
        response = Mock(status_code=401)
        get.return_value.raise_for_status.side_effect = requests.HTTPError(
            response=response
        )

        with self.assertRaises(requests.HTTPError):
            self.service.fetch_tweets("query", "kawaii")
