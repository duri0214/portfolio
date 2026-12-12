from dataclasses import dataclass
from math import isfinite
from typing import Literal

MIN_CONFIDENCE_FOR_AUTO_SELECTION = 0.8


@dataclass(frozen=True)
class SurveyFieldCandidate:
    """通知から抽出した基本項目の値と確認用根拠。

    Attributes:
        value: 抽出した文字列。読み取れない場合は None。
        confidence: AI が返した 0 以上 1 以下の信頼度。
        evidence: 値を判断した通知上の短い根拠。
    """

    value: str | None
    confidence: float
    evidence: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.confidence, (int, float))
            or isinstance(self.confidence, bool)
            or not isfinite(self.confidence)
            or not 0 <= self.confidence <= 1
        ):
            raise ValueError("confidence must be between 0 and 1")

    @property
    def needs_review(self) -> bool:
        """値がない、または信頼度が低く人の確認が必要かを返します。"""
        return not self.value or self.confidence < MIN_CONFIDENCE_FOR_AUTO_SELECTION


@dataclass(frozen=True)
class SurveyParcelCandidate:
    """別紙から抽出した一筆分の地番・住所・面積候補。

    Attributes:
        parcel_reference: 抽出した地番。
        address_hint: 地番照合に使う字名・住所。
        area_text: 資料に記載された面積表記。
        area_square_meters: ㎡に確実に読み替えられる場合の面積。
        area_kind: 面積の種類。registered、current、unknown のいずれか。
        confidence: AI が返した 0 以上 1 以下の信頼度。
        evidence: 値を判断した資料上の短い根拠。
    """

    parcel_reference: str | None
    address_hint: str | None
    area_text: str | None
    area_square_meters: float | None
    area_kind: Literal["registered", "current", "unknown"]
    confidence: float
    evidence: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.confidence, (int, float))
            or isinstance(self.confidence, bool)
            or not isfinite(self.confidence)
            or not 0 <= self.confidence <= 1
        ):
            raise ValueError("confidence must be between 0 and 1")
        if self.area_square_meters is not None and (
            not isfinite(self.area_square_meters) or self.area_square_meters < 0
        ):
            raise ValueError("area_square_meters must be finite and non-negative")
        if self.area_kind not in ("registered", "current", "unknown"):
            raise ValueError("area_kind must be registered, current, or unknown")


@dataclass(frozen=True)
class ForestSurveyExtractionCandidate:
    """保存前に人が確認・編集する森林管理意向調査の抽出結果。

    Attributes:
        name: 調査名候補。
        issuer: 発行元候補。
        issued_on: 発行日の原文候補。
        response_deadline: 回答期限の原文候補。
        parcels: 別紙から抽出した対象筆候補。
    """

    name: SurveyFieldCandidate
    issuer: SurveyFieldCandidate
    issued_on: SurveyFieldCandidate
    response_deadline: SurveyFieldCandidate
    parcels: tuple[SurveyParcelCandidate, ...]


@dataclass(frozen=True)
class LandRegistryMatchCandidate:
    """意向調査の地番候補照合に使う登記簿の最小情報。

    Attributes:
        land_id: 登記簿レコードの主キー。
        address: 字名と地番を含む登記簿住所。
        registered_area: 登記面積（㎡）。
        current_area: 現況面積（㎡）。
    """

    land_id: int
    address: str
    registered_area: int
    current_area: int


@dataclass(frozen=True)
class SurveyParcelMatchSuggestion:
    """抽出した一筆候補と照合できた登記簿 ID、初期選択の判断結果。

    Attributes:
        candidate: 資料から抽出した一筆候補。
        matching_land_ids: 地番または住所が一致した登記簿 ID。
        area_conflict_land_ids: 抽出面積が登記面積・現況面積と合わない ID。
        selected_land_id: 自動で初期選択する ID。人の確認を要する場合は None。
        review_message: 初期選択を行ったか、なぜ確認が必要かを示す文言。
    """

    candidate: SurveyParcelCandidate
    matching_land_ids: tuple[int, ...]
    area_conflict_land_ids: tuple[int, ...]
    selected_land_id: int | None
    review_message: str
