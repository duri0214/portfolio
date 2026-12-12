from dataclasses import dataclass
from math import isfinite

MIN_CONFIDENCE_FOR_AUTO_INPUT = 0.8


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
        return not self.value or self.confidence < MIN_CONFIDENCE_FOR_AUTO_INPUT


@dataclass(frozen=True)
class ForestSurveyExtractionCandidate:
    """保存前に人が確認・編集する森林管理意向調査の抽出結果。

    Attributes:
        name: 調査名候補。
        issuer: 発行元候補。
        issued_on: 発行日の原文候補。
        response_deadline: 回答期限の原文候補。
    """

    name: SurveyFieldCandidate
    issuer: SurveyFieldCandidate
    issued_on: SurveyFieldCandidate
    response_deadline: SurveyFieldCandidate
