"""市区町村別土壌構成の類似度を検証する。"""

from django.test import SimpleTestCase

from soil_analysis.domain.service.municipality_soil_similarity import (
    MunicipalitySoilSimilarityService,
)
from soil_analysis.domain.valueobject.municipality_soil_similarity import (
    MunicipalitySoilProfile,
    SoilAreaProfile,
    SoilComparisonLevel,
)


class MunicipalitySoilSimilarityServiceTest(SimpleTestCase):
    def test_selected_level_changes_similarity_and_composition_differences(self):
        """
        シナリオ:
        - 入力: 土壌群・亜群は同じで、統群と土壌名の構成が異なる二地域。
        - 処理: 土壌群、亜群、統群、土壌名の粒度をそれぞれ比較する。
        - 期待値: 粗い分類ほど類似し、細かな分類では差分の名称と比率が示されること。
        """
        target = _profile(
            "02201",
            "青森市",
            (
                _soil_area("A", "A1", "A11", "土壌X", 60),
                _soil_area("A", "A2", "A21", "土壌Y", 40),
            ),
            municipality_area_sq_m=5_000_000,
            unclassified_area_sq_m=1_000_000,
        )
        candidate = _profile(
            "03201",
            "盛岡市",
            (
                _soil_area("A", "A1", "A21", "土壌Y", 60),
                _soil_area("A", "A2", "A11", "土壌X", 40),
            ),
            municipality_area_sq_m=5_000_000,
            unclassified_area_sq_m=1_000_000,
        )

        group_comparison = MunicipalitySoilSimilarityService.compare(
            target, [candidate], SoilComparisonLevel.SOIL_GROUP
        )
        subgroup_comparison = MunicipalitySoilSimilarityService.compare(
            target, [candidate], SoilComparisonLevel.SOIL_SUBGROUP
        )
        series_comparison = MunicipalitySoilSimilarityService.compare(
            target, [candidate], SoilComparisonLevel.SOIL_SERIES
        )
        name_comparison = MunicipalitySoilSimilarityService.compare(
            target, [candidate], SoilComparisonLevel.SOIL_NAME
        )

        self.assertEqual(group_comparison["comparisons"][0].similarity_percent, 100)
        self.assertEqual(subgroup_comparison["comparisons"][0].similarity_percent, 100)
        self.assertEqual(series_comparison["comparisons"][0].similarity_percent, 0)
        self.assertEqual(name_comparison["comparisons"][0].similarity_percent, 80)
        self.assertEqual(
            series_comparison["comparisons"][0].composition_differences[0].label,
            "A / A1 / A11",
        )
        self.assertEqual(
            series_comparison["comparisons"][0]
            .composition_differences[0]
            .difference_points,
            60,
        )
        self.assertEqual(
            series_comparison["comparisons"][0]
            .composition_differences[1]
            .difference_points,
            -60,
        )
        self.assertEqual(
            group_comparison["target_reliability_warnings"],
            ("市区町村面積が10 km²未満", "未分類面積が市区町村面積の20%以上"),
        )
        self.assertEqual(
            group_comparison["comparisons"][0].reliability_warnings,
            ("市区町村面積が10 km²未満", "未分類面積が市区町村面積の20%以上"),
        )
        self.assertEqual(
            group_comparison["comparisons"][0].unclassified_ratio_percent, 20
        )

    def test_similarities_are_ranked_by_total_variation_distance(self):
        """
        シナリオ:
        - 入力: 対象と同じ構成の地域、構成比が異なる地域、分類面積のない地域。
        - 処理: 土壌群の構成比から類似地域を順位付けする。
        - 期待値: 距離が最小の地域が先頭になり、分類面積のない地域は除外されること。
        """
        target = _profile(
            "02201",
            "青森市",
            (
                _soil_area("A", "A1", "A11", "黒ボク土", 80),
                _soil_area("B", "B1", "B11", "褐色森林土", 20),
            ),
        )
        matching = _profile(
            "03201",
            "盛岡市",
            (
                _soil_area("A", "A1", "A11", "別の土壌名", 80),
                _soil_area("B", "B1", "B11", "別の土壌名2", 20),
            ),
        )
        different = _profile(
            "04201",
            "仙台市",
            (
                _soil_area("A", "A1", "A11", "黒ボク土", 50),
                _soil_area("B", "B1", "B11", "褐色森林土", 50),
            ),
        )
        empty = _profile("05201", "秋田市", ())

        result = MunicipalitySoilSimilarityService.compare(
            target,
            [different, empty, matching],
            SoilComparisonLevel.SOIL_GROUP,
        )

        self.assertEqual(
            [row.municipality_code for row in result["comparisons"]],
            ["03201", "04201"],
        )
        self.assertEqual(result["comparisons"][0].similarity_percent, 100)
        self.assertEqual(result["comparisons"][1].similarity_percent, 70)
        self.assertEqual(result["comparisons"][0].composition_differences, ())


def _profile(
    municipality_code: str,
    municipality_name: str,
    soil_areas: tuple[SoilAreaProfile, ...],
    municipality_area_sq_m: float = 20_000_000,
    unclassified_area_sq_m: float = 0,
) -> MunicipalitySoilProfile:
    classified_area_sq_m = sum(soil_area.area_sq_m for soil_area in soil_areas)
    return MunicipalitySoilProfile(
        municipality_code=municipality_code,
        municipality_name=municipality_name,
        prefecture_code=municipality_code[:2],
        municipality_area_sq_m=municipality_area_sq_m,
        classified_area_sq_m=classified_area_sq_m,
        unclassified_area_sq_m=unclassified_area_sq_m,
        soil_areas=soil_areas,
    )


def _soil_area(
    group_code: str,
    subgroup_code: str,
    series_code: str,
    soil_name: str,
    area_sq_m: float,
) -> SoilAreaProfile:
    return SoilAreaProfile(
        soil_group_code=group_code,
        soil_subgroup_code=subgroup_code,
        soil_series_code=series_code,
        soil_name=soil_name,
        area_sq_m=area_sq_m,
    )
