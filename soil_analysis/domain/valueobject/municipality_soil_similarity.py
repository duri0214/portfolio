"""市区町村の土壌構成比較に使う値を定義する。"""

from dataclasses import dataclass
from enum import StrEnum


class SoilComparisonLevel(StrEnum):
    """
    土壌構成を比較する分類粒度。

    Attributes:
        SOIL_GROUP: 土壌群単位で比較する。
        SOIL_SUBGROUP: 親の土壌群を含む土壌亜群単位で比較する。
        SOIL_SERIES: 親の土壌群・亜群を含む土壌統群単位で比較する。
        SOIL_NAME: 土壌名単位で比較する。
    """

    SOIL_GROUP = "group"
    SOIL_SUBGROUP = "subgroup"
    SOIL_SERIES = "series"
    SOIL_NAME = "name"

    @property
    def label(self) -> str:
        """画面に表示する分類粒度の名称を返す。"""
        return {
            SoilComparisonLevel.SOIL_GROUP: "土壌群",
            SoilComparisonLevel.SOIL_SUBGROUP: "土壌亜群",
            SoilComparisonLevel.SOIL_SERIES: "土壌統群",
            SoilComparisonLevel.SOIL_NAME: "土壌名",
        }[self]

    @property
    def fields(self) -> tuple[str, ...]:
        """比較分類を一意に識別する土壌属性を返す。"""
        return {
            SoilComparisonLevel.SOIL_GROUP: ("soil_group_code",),
            SoilComparisonLevel.SOIL_SUBGROUP: (
                "soil_group_code",
                "soil_subgroup_code",
            ),
            SoilComparisonLevel.SOIL_SERIES: (
                "soil_group_code",
                "soil_subgroup_code",
                "soil_series_code",
            ),
            SoilComparisonLevel.SOIL_NAME: ("soil_name",),
        }[self]


@dataclass(frozen=True, slots=True)
class SoilAreaProfile:
    """
    一つの市区町村における土壌分類の交差面積。

    Attributes:
        soil_group_code: 土壌群コード。
        soil_subgroup_code: 土壌亜群コード。
        soil_series_code: 土壌統群コード。
        soil_name: 土壌名。
        area_sq_m: 分類に該当する交差面積（平方メートル）。
    """

    soil_group_code: str
    soil_subgroup_code: str
    soil_series_code: str
    soil_name: str
    area_sq_m: float

    def __post_init__(self) -> None:
        if self.area_sq_m < 0:
            raise ValueError("土壌分類面積は0以上である必要があります。")


@dataclass(frozen=True, slots=True)
class MunicipalitySoilProfile:
    """
    比較に使う市区町村の土壌面積構成と対象面積。

    Attributes:
        municipality_code: 市区町村コード。
        municipality_name: 市区町村名。
        prefecture_code: 都道府県コード。
        municipality_area_sq_m: 市区町村の総面積（平方メートル）。
        classified_area_sq_m: 土壌分類済み面積（平方メートル）。
        unclassified_area_sq_m: 土壌図で分類できなかった面積（平方メートル）。
        soil_areas: 土壌分類ごとの交差面積。
    """

    municipality_code: str
    municipality_name: str
    prefecture_code: str
    municipality_area_sq_m: float
    classified_area_sq_m: float
    unclassified_area_sq_m: float
    soil_areas: tuple[SoilAreaProfile, ...]

    def __post_init__(self) -> None:
        if (
            min(
                self.municipality_area_sq_m,
                self.classified_area_sq_m,
                self.unclassified_area_sq_m,
            )
            < 0
        ):
            raise ValueError("市区町村の面積は0以上である必要があります。")


@dataclass(frozen=True, slots=True)
class SoilCompositionDifference:
    """
    比較する二地域の分類別構成比の差。

    Attributes:
        label: 比較する土壌分類の表示名。
        target_ratio: 対象地域の構成比（パーセント）。
        municipality_ratio: 比較先の構成比（パーセント）。
        difference_points: 比較先の構成比から対象地域を引いた差（ポイント）。
    """

    label: str
    target_ratio: float
    municipality_ratio: float
    difference_points: float


@dataclass(frozen=True, slots=True)
class MunicipalitySoilSimilarity:
    """
    対象地域との土壌構成比較結果。

    Attributes:
        municipality_code: 比較先の市区町村コード。
        municipality_name: 比較先の市区町村名。
        similarity_percent: 対象地域との類似度（パーセント）。
        municipality_area_sq_m: 比較先の市区町村面積（平方メートル）。
        classified_area_sq_m: 比較先の分類済み面積（平方メートル）。
        unclassified_ratio_percent: 比較先の市区町村面積に対する未分類率。
        reliability_warnings: 面積や未分類率に基づく確認事項。
        composition_differences: 構成比差が大きい土壌分類。
    """

    municipality_code: str
    municipality_name: str
    similarity_percent: float
    municipality_area_sq_m: float
    classified_area_sq_m: float
    unclassified_ratio_percent: float
    reliability_warnings: tuple[str, ...]
    composition_differences: tuple[SoilCompositionDifference, ...]

    def __post_init__(self) -> None:
        if not 0 <= self.similarity_percent <= 100:
            raise ValueError("類似度は0から100の範囲である必要があります。")
