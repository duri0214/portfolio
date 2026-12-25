"""市区町村ごとの土壌構成から類似地域を順位付けする。"""

from collections import defaultdict

from soil_analysis.domain.service.soil_classification import SoilClassificationService
from soil_analysis.domain.valueobject.municipality_soil_similarity import (
    MunicipalitySoilProfile,
    MunicipalitySoilSimilarity,
    SoilComparisonLevel,
    SoilCompositionDifference,
)


class MunicipalitySoilSimilarityService:
    """
    構成比の全変動距離から市区町村の類似度を算出する。

    Attributes:
        SMALL_MUNICIPALITY_AREA_SQ_M: 小面積として注意する市区町村面積。
        HIGH_UNCLASSIFIED_RATIO_PERCENT: 未分類率の注意表示しきい値。
        RESULT_LIMIT: 画面に返す類似地域の上限数。
        DIFFERENCE_LIMIT: 類似地域ごとに表示する構成比差の上限数。
    """

    SMALL_MUNICIPALITY_AREA_SQ_M = 10_000_000
    HIGH_UNCLASSIFIED_RATIO_PERCENT = 20
    RESULT_LIMIT = 10
    DIFFERENCE_LIMIT = 3

    @classmethod
    def compare(
        cls,
        target: MunicipalitySoilProfile,
        candidates: list[MunicipalitySoilProfile],
        level: SoilComparisonLevel,
    ) -> dict:
        """他都道府県の構成比を比較し、類似度の高い順に返す。"""
        target_distribution = cls._distribution(target, level)
        comparisons = []
        if target_distribution:
            for candidate in candidates:
                candidate_distribution = cls._distribution(candidate, level)
                if not candidate_distribution:
                    continue
                distance_points = cls._distance_points(
                    target_distribution, candidate_distribution
                )
                comparisons.append(
                    MunicipalitySoilSimilarity(
                        municipality_code=candidate.municipality_code,
                        municipality_name=candidate.municipality_name,
                        similarity_percent=min(100, max(0, 100 - distance_points)),
                        municipality_area_sq_m=candidate.municipality_area_sq_m,
                        classified_area_sq_m=candidate.classified_area_sq_m,
                        unclassified_ratio_percent=cls._unclassified_ratio_percent(
                            candidate
                        ),
                        reliability_warnings=cls._reliability_warnings(candidate),
                        composition_differences=cls._composition_differences(
                            target_distribution, candidate_distribution, level
                        ),
                    )
                )
        comparisons.sort(
            key=lambda item: (-item.similarity_percent, item.municipality_code)
        )
        return {
            "comparisons": comparisons[: cls.RESULT_LIMIT],
            "target_reliability_warnings": cls._reliability_warnings(target),
            "target_unclassified_ratio_percent": cls._unclassified_ratio_percent(
                target
            ),
            "has_target_classified_area": bool(target_distribution),
            "candidate_count": len(comparisons),
        }

    @classmethod
    def _distribution(
        cls, profile: MunicipalitySoilProfile, level: SoilComparisonLevel
    ) -> dict[tuple[str, ...], float]:
        """選択された粒度の分類済面積構成比を返す。"""
        area_by_category = defaultdict(float)
        for soil_area in profile.soil_areas:
            key = tuple(getattr(soil_area, field) for field in level.fields)
            area_by_category[key] += soil_area.area_sq_m
        total_area = sum(area_by_category.values())
        if total_area <= 0:
            return {}
        return {key: area / total_area * 100 for key, area in area_by_category.items()}

    @staticmethod
    def _distance_points(
        target: dict[tuple[str, ...], float],
        candidate: dict[tuple[str, ...], float],
    ) -> float:
        """構成比の全変動距離を0から100ポイントの範囲で返す。"""
        categories = sorted(target.keys() | candidate.keys())
        return (
            sum(
                abs(target.get(category, 0) - candidate.get(category, 0))
                for category in categories
            )
            / 2
        )

    @classmethod
    def _composition_differences(
        cls,
        target: dict[tuple[str, ...], float],
        candidate: dict[tuple[str, ...], float],
        level: SoilComparisonLevel,
    ) -> tuple[SoilCompositionDifference, ...]:
        """構成比の差が大きい分類を上位から返す。"""
        categories = sorted(target.keys() | candidate.keys())
        differences = []
        for category in categories:
            target_ratio = target.get(category, 0)
            candidate_ratio = candidate.get(category, 0)
            difference_points = target_ratio - candidate_ratio
            if abs(difference_points) < 0.05:
                continue
            differences.append(
                SoilCompositionDifference(
                    label=cls._category_label(category, level),
                    target_ratio=target_ratio,
                    municipality_ratio=candidate_ratio,
                    difference_points=difference_points,
                )
            )
        differences.sort(key=lambda item: (-abs(item.difference_points), item.label))
        return tuple(differences[: cls.DIFFERENCE_LIMIT])

    @staticmethod
    def _category_label(category: tuple[str, ...], level: SoilComparisonLevel) -> str:
        """分類コードまたは土壌名を画面表示用に整える。"""
        if level is SoilComparisonLevel.SOIL_GROUP:
            return SoilClassificationService.get_soil_group_name(category[0])
        if level is SoilComparisonLevel.SOIL_SUBGROUP:
            group_name = SoilClassificationService.get_soil_group_name(category[0])
            return f"{group_name} / {category[1]}"
        if level is SoilComparisonLevel.SOIL_SERIES:
            group_name = SoilClassificationService.get_soil_group_name(category[0])
            return f"{group_name} / {category[1]} / {category[2]}"
        return SoilClassificationService.normalize_soil_name(category[0])

    @classmethod
    def _reliability_warnings(cls, profile: MunicipalitySoilProfile) -> tuple[str, ...]:
        """比較対象面積と未分類率から確認が必要な条件を返す。"""
        warnings = []
        if profile.municipality_area_sq_m < cls.SMALL_MUNICIPALITY_AREA_SQ_M:
            warnings.append("市区町村面積が10 km²未満")
        if (
            cls._unclassified_ratio_percent(profile)
            >= cls.HIGH_UNCLASSIFIED_RATIO_PERCENT
        ):
            warnings.append("未分類面積が市区町村面積の20%以上")
        return tuple(warnings)

    @staticmethod
    def _unclassified_ratio_percent(profile: MunicipalitySoilProfile) -> float:
        """市区町村面積に占める未分類面積の割合を返す。"""
        if profile.municipality_area_sq_m <= 0:
            return 100
        return profile.unclassified_area_sq_m / profile.municipality_area_sq_m * 100
