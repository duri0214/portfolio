import base64
import json
import os
import re
import unicodedata
from datetime import date

from openai import OpenAIError

from lib.llm.service.responses import LlmResponsesService
from lib.llm.valueobject.config import ModelDefaults, OpenAIResponsesConfig
from lib.llm.valueobject.responses import ResponsesRequest
from soil_analysis.domain.valueobject.forest_management_survey_import import (
    ForestSurveyExtractionCandidate,
    SurveyFieldCandidate,
)

FIELD_SCHEMA = {
    "type": "object",
    "properties": {
        "value": {"type": ["string", "null"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "evidence": {"type": "string"},
    },
    "required": ["value", "confidence", "evidence"],
    "additionalProperties": False,
}

EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "name": FIELD_SCHEMA,
        "issuer": FIELD_SCHEMA,
        "issued_on": FIELD_SCHEMA,
        "response_deadline": FIELD_SCHEMA,
    },
    "required": ["name", "issuer", "issued_on", "response_deadline"],
    "additionalProperties": False,
}


class SurveyDocumentAnalysisError(Exception):
    """外部 AI が通知を解析できない場合に返す安全なエラー。"""


class ForestManagementSurveyExtractionService:
    """アップロードされた資料を外部 AI で解析し、未保存の入力候補を返します。

    AI の出力をデータベースへ保存せず、型と値を検証した候補として呼び出し側へ返します。
    """

    INSTRUCTIONS = """
あなたは森林管理意向調査の通知と別紙から、登録画面の入力候補だけを抽出します。
資料の書式は固定ではありません。資料に明記された情報だけを返し、推測や補完をしないでください。
調査名、発行元、発行日、回答期限だけを抽出してください。
氏名、所有者名、連絡先など、指定された項目以外の個人情報は抽出しないでください。
各値には短い原文の根拠と、読み取りの信頼度を0から1で付けてください。
日付は原文のまま返してください。西暦への換算、2桁年の補完、曖昧な日付の決め打ちは禁止です。
読めない項目のvalueはnullにしてください。
""".strip()

    def extract_document(
        self, *, document_bytes: bytes, content_type: str
    ) -> ForestSurveyExtractionCandidate:
        """画像または PDF を解析し、検証済みの登録候補を返します。

        Args:
            document_bytes: アップロード中のファイル内容。
            content_type: 入力検証済みの MIME タイプ。

        Returns:
            ForestSurveyExtractionCandidate: 保存処理に渡す前の抽出候補。

        Raises:
            SurveyDocumentAnalysisError: API キー、外部 API、または応答形式に問題がある場合。
        """
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise SurveyDocumentAnalysisError(
                "AI 解析を利用できません。サーバーの接続設定を確認してください。"
            )

        file_data = base64.b64encode(document_bytes).decode("ascii")
        content = [
            {"type": "input_text", "text": "資料から入力候補を抽出してください。"}
        ]
        if content_type == "application/pdf":
            content.append(
                {
                    "type": "input_file",
                    "filename": "survey-document.pdf",
                    "file_data": f"data:application/pdf;base64,{file_data}",
                }
            )
        elif content_type in {"image/jpeg", "image/png"}:
            content.append(
                {
                    "type": "input_image",
                    "image_url": f"data:{content_type};base64,{file_data}",
                    "detail": "high",
                }
            )
        else:
            raise SurveyDocumentAnalysisError("対応していないファイル形式です。")

        try:
            response = LlmResponsesService(
                OpenAIResponsesConfig.from_profile(
                    ModelDefaults.AI_AGENT,
                    api_key=api_key,
                    max_tokens=8000,
                    timeout=60.0,
                    max_retries=1,
                )
            ).retrieve_answer(
                ResponsesRequest(
                    instructions=self.INSTRUCTIONS,
                    input=[{"role": "user", "content": content}],
                    text={
                        "format": {
                            "type": "json_schema",
                            "name": "forest_management_survey_extraction",
                            "strict": True,
                            "schema": EXTRACTION_SCHEMA,
                        }
                    },
                    store=False,
                )
            )
        except OpenAIError as error:
            raise SurveyDocumentAnalysisError("AI 解析に失敗しました。") from error

        try:
            payload = json.loads(response.answer)
            return self._to_candidate(payload)
        except (
            AttributeError,
            json.JSONDecodeError,
            KeyError,
            TypeError,
            ValueError,
        ) as error:
            raise SurveyDocumentAnalysisError(
                "AI の読み取り結果を検証できませんでした。"
            ) from error

    @classmethod
    def _to_candidate(
        cls, payload: dict[str, object]
    ) -> ForestSurveyExtractionCandidate:
        return ForestSurveyExtractionCandidate(
            name=cls._field_candidate(payload["name"]),
            issuer=cls._field_candidate(payload["issuer"]),
            issued_on=cls._field_candidate(payload["issued_on"]),
            response_deadline=cls._field_candidate(payload["response_deadline"]),
        )

    @staticmethod
    def _field_candidate(value: object) -> SurveyFieldCandidate:
        if not isinstance(value, dict):
            raise TypeError("field candidate must be an object")
        text = value["value"]
        confidence = value["confidence"]
        evidence = value["evidence"]
        if text is not None and not isinstance(text, str):
            raise TypeError("field value must be text or null")
        if not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
            raise TypeError("confidence must be numeric")
        if not isinstance(evidence, str):
            raise TypeError("evidence must be text")
        return SurveyFieldCandidate(
            value=text.strip()[:200] if text else None,
            confidence=float(confidence),
            evidence=evidence.strip()[:200],
        )


def normalize_four_digit_date(value: str | None) -> str | None:
    """明示された4桁年の日付だけを YYYY-MM-DD に正規化します。

    Args:
        value: 資料から抽出した日付の原文。

    Returns:
        str | None: 有効な4桁年の日付。曖昧または不正な日付は None。
    """
    if not value:
        return None
    normalized = unicodedata.normalize("NFKC", value).strip()
    matches = list(
        re.finditer(
            r"(?<!\d)(?P<year>\d{4})\s*(?:年|[./-])\s*"
            r"(?P<month>\d{1,2})\s*(?:月|[./-])\s*"
            r"(?P<day>\d{1,2})\s*日?(?!\d)",
            normalized,
        )
    )
    if len(matches) != 1:
        return None
    match = matches[0]
    try:
        return date(
            int(match.group("year")),
            int(match.group("month")),
            int(match.group("day")),
        ).isoformat()
    except ValueError:
        return None


def normalize_date_candidate(value: str | None) -> str | None:
    """明示された日付候補を YYYY-MM-DD に正規化します。

    西暦または令和・平成・昭和の日付が一つだけ特定できる場合に正規化します。
    日付の後ろに「まで」などの文言が付いていても、日付部分が一意なら扱います。

    Args:
        value: 資料から抽出した日付候補。

    Returns:
        str | None: フォームへ反映できる日付。曖昧または不正な候補は None。
    """
    normalized_date = normalize_four_digit_date(value)
    if normalized_date:
        return normalized_date
    if not value:
        return None

    normalized = unicodedata.normalize("NFKC", value).strip()
    matches = list(
        re.finditer(
            r"(?P<era>令和|平成|昭和)\s*"
            r"(?P<year>元|\d{1,2})\s*年\s*"
            r"(?P<month>\d{1,2})\s*月\s*(?P<day>\d{1,2})\s*日",
            normalized,
        )
    )
    if len(matches) != 1:
        return None
    match = matches[0]

    era_data = {
        "令和": (2018, date(2019, 5, 1), None),
        "平成": (1988, date(1989, 1, 8), date(2019, 4, 30)),
        "昭和": (1925, date(1926, 12, 25), date(1989, 1, 7)),
    }
    offset, era_start, era_end = era_data[match.group("era")]
    era_year = 1 if match.group("year") == "元" else int(match.group("year"))
    try:
        candidate = date(
            offset + era_year,
            int(match.group("month")),
            int(match.group("day")),
        )
    except ValueError:
        return None

    if candidate < era_start or (era_end is not None and candidate > era_end):
        return None
    return candidate.isoformat()
