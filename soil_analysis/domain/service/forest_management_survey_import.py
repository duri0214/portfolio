import base64
import json
import math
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
    LandRegistryMatchCandidate,
    MIN_CONFIDENCE_FOR_AUTO_SELECTION,
    SurveyFieldCandidate,
    SurveyParcelCandidate,
    SurveyParcelMatchSuggestion,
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
        "parcels": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "parcel_reference": {"type": ["string", "null"]},
                    "address_hint": {"type": ["string", "null"]},
                    "area_text": {"type": ["string", "null"]},
                    "area_square_meters": {"type": ["number", "null"]},
                    "area_kind": {
                        "type": "string",
                        "enum": ["registered", "current", "unknown"],
                    },
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "evidence": {"type": "string"},
                },
                "required": [
                    "parcel_reference",
                    "address_hint",
                    "area_text",
                    "area_square_meters",
                    "area_kind",
                    "confidence",
                    "evidence",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": ["name", "issuer", "issued_on", "response_deadline", "parcels"],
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
調査名、発行元、発行日、回答期限、別紙の地番、字名や住所、面積を抽出してください。
氏名、所有者名、連絡先など、指定された項目以外の個人情報は抽出しないでください。
各値には短い原文の根拠と、読み取りの信頼度を0から1で付けてください。
日付は原文のまま返してください。西暦への換算、2桁年の補完、曖昧な日付の決め打ちは禁止です。
面積は原文表記を返してください。単位が明記され、平方メートルへ確実に変換できる場合だけarea_square_metersを設定し、
登録面積か現況面積か不明ならarea_kindはunknownにしてください。
読めない項目のvalueはnull、該当する筆がない場合はparcelsを空配列にしてください。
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
        parcels_data = payload["parcels"]
        if not isinstance(parcels_data, list):
            raise TypeError("parcels must be a list")

        parcels = tuple(cls._parcel_candidate(item) for item in parcels_data)
        return ForestSurveyExtractionCandidate(
            name=cls._field_candidate(payload["name"]),
            issuer=cls._field_candidate(payload["issuer"]),
            issued_on=cls._field_candidate(payload["issued_on"]),
            response_deadline=cls._field_candidate(payload["response_deadline"]),
            parcels=parcels,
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

    @classmethod
    def _parcel_candidate(cls, value: object) -> SurveyParcelCandidate:
        if not isinstance(value, dict):
            raise TypeError("parcel candidate must be an object")
        parcel_reference = cls._optional_text(value["parcel_reference"])
        address_hint = cls._optional_text(value["address_hint"])
        area_text = cls._optional_text(value["area_text"])
        confidence = value["confidence"]
        area = value["area_square_meters"]
        area_kind = value["area_kind"]
        evidence = value["evidence"]
        if not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
            raise TypeError("confidence must be numeric")
        if area is not None and (
            not isinstance(area, (int, float))
            or isinstance(area, bool)
            or not math.isfinite(area)
        ):
            raise TypeError("area must be numeric or null")
        if not isinstance(area_kind, str) or not isinstance(evidence, str):
            raise TypeError("parcel area kind and evidence must be text")
        return SurveyParcelCandidate(
            parcel_reference=parcel_reference,
            address_hint=address_hint,
            area_text=area_text,
            area_square_meters=float(area) if area is not None else None,
            area_kind=area_kind,
            confidence=float(confidence),
            evidence=evidence.strip()[:200],
        )

    @staticmethod
    def _optional_text(value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise TypeError("candidate text must be text or null")
        return value.strip()[:255] or None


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


def suggest_parcel_matches(
    candidates: tuple[SurveyParcelCandidate, ...],
    lands: list[LandRegistryMatchCandidate],
) -> tuple[SurveyParcelMatchSuggestion, ...]:
    """抽出した各地番を登記簿に照合し、安全な初期選択候補を返します。

    地番または住所が一致する一筆だけを信頼度と面積も確認して初期選択します。
    同じ地番の複数筆、住所の矛盾、面積不一致、低信頼度は自動選択しません。

    Args:
        candidates: 通知・別紙から抽出した地番候補。
        lands: 登記簿全筆から作った照合用データ。

    Returns:
        tuple[SurveyParcelMatchSuggestion, ...]: 一候補ごとの一致筆と初期選択案。
    """
    suggestions = []
    for candidate in candidates:
        reference = _normalize_land_text(candidate.parcel_reference or "")
        address_hint = _normalize_land_text(candidate.address_hint or "")
        number_matches = [
            land
            for land in lands
            if reference and _contains_land_reference(land.address, reference)
        ]
        address_matches = [
            land
            for land in lands
            if address_hint and _contains_land_reference(land.address, address_hint)
        ]

        location_conflict = False
        if number_matches and address_matches:
            narrowed = [
                land
                for land in number_matches
                if land.land_id in {x.land_id for x in address_matches}
            ]
            if narrowed:
                potential_matches = narrowed
            else:
                potential_matches = number_matches
                location_conflict = True
        else:
            potential_matches = number_matches or address_matches

        area_conflict_ids = tuple(
            land.land_id
            for land in potential_matches
            if not _area_matches(candidate, land)
        )
        compatible = [
            land for land in potential_matches if land.land_id not in area_conflict_ids
        ]
        selected_land_id = None
        if (
            len(compatible) == 1
            and candidate.confidence >= MIN_CONFIDENCE_FOR_AUTO_SELECTION
            and not location_conflict
        ):
            selected_land_id = compatible[0].land_id

        if not potential_matches:
            review_message = "台帳に一致する地番・住所がありません。"
        elif area_conflict_ids and not compatible:
            review_message = "地番・住所の候補はありますが、面積が台帳と一致しません。"
        elif location_conflict:
            review_message = "抽出された字名・住所と地番の候補が一致しません。"
        elif candidate.confidence < MIN_CONFIDENCE_FOR_AUTO_SELECTION:
            review_message = "地番の信頼度が低いため、自動選択しません。"
        elif len(compatible) > 1:
            review_message = "複数筆が一致しました。字名・面積を確認してください。"
        elif selected_land_id is not None:
            review_message = "一致する筆が1件のため、初期選択しました。"
        else:
            review_message = "面積と登記簿の内容を確認してください。"

        suggestions.append(
            SurveyParcelMatchSuggestion(
                candidate=candidate,
                matching_land_ids=tuple(land.land_id for land in potential_matches),
                area_conflict_land_ids=area_conflict_ids,
                selected_land_id=selected_land_id,
                review_message=review_message,
            )
        )
    return tuple(suggestions)


def _normalize_land_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = re.sub(r"\s+", "", normalized)
    normalized = normalized.replace("番地", "-").replace("番", "-").replace("号", "")
    return re.sub(r"-{2,}", "-", normalized).strip("-")


def _contains_land_reference(address: str, reference: str) -> bool:
    normalized_address = _normalize_land_text(address)
    normalized_reference = _normalize_land_text(reference)
    if not normalized_reference:
        return False
    pattern = re.escape(normalized_reference)
    return re.search(rf"(?<!\d){pattern}(?!\d)", normalized_address) is not None


def _area_matches(
    candidate: SurveyParcelCandidate,
    land: LandRegistryMatchCandidate,
) -> bool:
    if candidate.area_square_meters is None:
        return True
    if candidate.area_kind == "registered":
        areas = (land.registered_area,)
    elif candidate.area_kind == "current":
        areas = (land.current_area,)
    else:
        areas = (land.registered_area, land.current_area)
    return any(abs(candidate.area_square_meters - area) < 1 for area in areas)
