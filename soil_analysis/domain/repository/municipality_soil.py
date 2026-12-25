"""市区町村境界と土壌面積集計の永続化を扱うリポジトリ。"""

from collections.abc import Iterable

from django.db.models import Count, Sum

from soil_analysis.domain.valueobject.municipality_soil_similarity import (
    MunicipalitySoilProfile,
    SoilAreaProfile,
    SoilComparisonLevel,
)
from soil_analysis.models import (
    MunicipalityBoundary,
    MunicipalityBoundaryDataset,
    MunicipalitySoilAggregation,
    MunicipalitySoilArea,
    SoilMapDataset,
    SoilMapPolygon,
)


class MunicipalitySoilRepository:
    """市区町村別土壌集計に必要なDB操作を集約する。"""

    @staticmethod
    def boundary_zip_file_exists(source_sha256: str) -> bool:
        """同じ境界ZIPがすでに取り込み済みかを返す。"""
        return MunicipalityBoundaryDataset.objects.filter(
            source_sha256=source_sha256
        ).exists()

    @staticmethod
    def deactivate_active_boundary_datasets() -> None:
        """現在有効な市区町村境界版を無効化する。"""
        MunicipalityBoundaryDataset.objects.filter(is_active=True).update(
            is_active=False
        )

    @staticmethod
    def create_boundary_dataset(**values) -> MunicipalityBoundaryDataset:
        """新しい市区町村境界版を保存して返す。"""
        return MunicipalityBoundaryDataset.objects.create(**values)

    @staticmethod
    def bulk_create_municipalities(
        dataset: MunicipalityBoundaryDataset, municipalities: list[dict]
    ) -> None:
        """市区町村境界をまとめて保存する。"""
        MunicipalityBoundary.objects.bulk_create(
            [
                MunicipalityBoundary(dataset=dataset, **municipality)
                for municipality in municipalities
            ],
            batch_size=200,
        )

    @staticmethod
    def get_active_boundary_dataset() -> MunicipalityBoundaryDataset | None:
        """地図表示に使う有効な市区町村境界版を返す。"""
        return MunicipalityBoundaryDataset.objects.filter(is_active=True).first()

    @staticmethod
    def get_active_soil_dataset() -> SoilMapDataset | None:
        """市区町村集計に使う有効な土壌図版を返す。"""
        return SoilMapDataset.objects.filter(is_active=True).first()

    @staticmethod
    def get_prefecture_coverage_counts(
        boundary_dataset: MunicipalityBoundaryDataset,
        soil_dataset: SoilMapDataset | None,
    ) -> dict[str, dict[str, int]]:
        """Return active boundary and aggregation counts by prefecture."""
        boundary_counts = {
            row["prefecture_code"]: row["count"]
            for row in MunicipalityBoundary.objects.filter(dataset=boundary_dataset)
            .values("prefecture_code")
            .annotate(count=Count("id"))
        }
        aggregation_counts = {}
        if soil_dataset:
            aggregation_counts = {
                row["municipality__prefecture_code"]: row["count"]
                for row in MunicipalitySoilAggregation.objects.filter(
                    soil_dataset=soil_dataset,
                    boundary_dataset=boundary_dataset,
                )
                .values("municipality__prefecture_code")
                .annotate(count=Count("id"))
            }
        return {
            prefecture_code: {
                "boundary_count": boundary_count,
                "aggregated_count": aggregation_counts.get(prefecture_code, 0),
            }
            for prefecture_code, boundary_count in boundary_counts.items()
        }

    @staticmethod
    def get_municipalities_for_prefecture(
        dataset: MunicipalityBoundaryDataset, prefecture_code: str
    ):
        """指定都道府県に属する市区町村境界を返す。"""
        return MunicipalityBoundary.objects.filter(
            dataset=dataset, prefecture_code=prefecture_code
        ).order_by("municipality_code")

    @staticmethod
    def get_municipality_count(dataset: MunicipalityBoundaryDataset) -> int:
        """指定した行政区域データに含まれる市区町村境界数を返す。"""
        return MunicipalityBoundary.objects.filter(dataset=dataset).count()

    @staticmethod
    def get_soil_polygons_for_prefecture(dataset: SoilMapDataset, prefecture_code: str):
        """指定都道府県の土壌Polygonを返す。"""
        return SoilMapPolygon.objects.filter(
            dataset=dataset, prefecture_code=prefecture_code
        ).only(
            "coordinates",
            "soil_group_code",
            "soil_subgroup_code",
            "soil_series_code",
            "soil_name",
        )

    @staticmethod
    def delete_aggregations(
        soil_dataset: SoilMapDataset, boundary_dataset: MunicipalityBoundaryDataset
    ) -> None:
        """同じ入力版の既存集計を削除する。"""
        MunicipalitySoilAggregation.objects.filter(
            soil_dataset=soil_dataset, boundary_dataset=boundary_dataset
        ).delete()

    @staticmethod
    def create_aggregation(**values) -> MunicipalitySoilAggregation:
        """市区町村ごとの集計結果を保存する。"""
        return MunicipalitySoilAggregation.objects.create(**values)

    @staticmethod
    def bulk_create_soil_areas(
        aggregation: MunicipalitySoilAggregation, soil_areas: list[dict]
    ) -> None:
        """市区町村の土壌分類別面積をまとめて保存する。"""
        MunicipalitySoilArea.objects.bulk_create(
            [
                MunicipalitySoilArea(aggregation=aggregation, **soil_area)
                for soil_area in soil_areas
            ],
            batch_size=500,
        )

    @staticmethod
    def get_municipality(
        dataset: MunicipalityBoundaryDataset, municipality_code: str
    ) -> MunicipalityBoundary | None:
        """有効境界版の市区町村を返す。"""
        return MunicipalityBoundary.objects.filter(
            dataset=dataset, municipality_code=municipality_code
        ).first()

    @staticmethod
    def get_aggregation(
        soil_dataset: SoilMapDataset,
        boundary_dataset: MunicipalityBoundaryDataset,
        municipality: MunicipalityBoundary,
    ) -> MunicipalitySoilAggregation | None:
        """入力版と市区町村に対応する集計結果を返す。"""
        return MunicipalitySoilAggregation.objects.filter(
            soil_dataset=soil_dataset,
            boundary_dataset=boundary_dataset,
            municipality=municipality,
        ).first()

    @staticmethod
    def get_prefecture_aggregations(
        soil_dataset: SoilMapDataset,
        boundary_dataset: MunicipalityBoundaryDataset,
        prefecture_code: str,
    ):
        """都道府県内の市区町村集計を市区町村コードごとに返す。"""
        return MunicipalitySoilAggregation.objects.filter(
            soil_dataset=soil_dataset,
            boundary_dataset=boundary_dataset,
            municipality__prefecture_code=prefecture_code,
        ).select_related("municipality")

    @staticmethod
    def get_soil_area_rows(aggregation: MunicipalitySoilAggregation):
        """詳細ページ用の土壌分類面積を返す。"""
        return aggregation.soil_areas.all()

    @staticmethod
    def build_soil_profile(
        aggregation: MunicipalitySoilAggregation,
        soil_area_rows: Iterable[MunicipalitySoilArea] | None = None,
    ) -> MunicipalitySoilProfile:
        """集計モデルと土壌面積行を比較用の値へ変換する。"""
        if soil_area_rows is None:
            soil_area_rows = aggregation.soil_areas.all()
        return MunicipalitySoilProfile(
            municipality_code=aggregation.municipality.municipality_code,
            municipality_name=aggregation.municipality.name,
            prefecture_code=aggregation.municipality.prefecture_code,
            municipality_area_sq_m=aggregation.municipality_area_sq_m,
            classified_area_sq_m=aggregation.classified_area_sq_m,
            unclassified_area_sq_m=aggregation.unclassified_area_sq_m,
            soil_areas=tuple(
                SoilAreaProfile(
                    soil_group_code=row.soil_group_code,
                    soil_subgroup_code=row.soil_subgroup_code,
                    soil_series_code=row.soil_series_code,
                    soil_name=row.soil_name,
                    area_sq_m=row.area_sq_m,
                )
                for row in soil_area_rows
            ),
        )

    @classmethod
    def get_other_prefecture_soil_profiles(
        cls,
        aggregation: MunicipalitySoilAggregation,
        level: SoilComparisonLevel,
    ) -> list[MunicipalitySoilProfile]:
        """同じ入力データ版で集計した他都道府県の市区町村構成を返す。"""
        area_fields = [f"soil_areas__{field}" for field in level.fields]
        candidate_rows = (
            MunicipalitySoilAggregation.objects.filter(
                soil_dataset_id=aggregation.soil_dataset_id,
                boundary_dataset_id=aggregation.boundary_dataset_id,
                classified_area_sq_m__gt=0,
            )
            .exclude(
                municipality__prefecture_code=aggregation.municipality.prefecture_code
            )
            .values(
                "municipality__municipality_code",
                "municipality__name",
                "municipality__prefecture_code",
                "municipality_area_sq_m",
                "classified_area_sq_m",
                "unclassified_area_sq_m",
                *area_fields,
            )
            .annotate(area_sq_m=Sum("soil_areas__area_sq_m"))
            .order_by("municipality__municipality_code", *area_fields)
        )
        profiles_by_code = {}
        for row in candidate_rows:
            municipality_code = row["municipality__municipality_code"]
            profile = profiles_by_code.setdefault(
                municipality_code,
                {
                    "municipality_code": municipality_code,
                    "municipality_name": row["municipality__name"],
                    "prefecture_code": row["municipality__prefecture_code"],
                    "municipality_area_sq_m": row["municipality_area_sq_m"],
                    "classified_area_sq_m": row["classified_area_sq_m"],
                    "unclassified_area_sq_m": row["unclassified_area_sq_m"],
                    "soil_areas": [],
                },
            )
            if row["area_sq_m"] is None:
                continue
            values = {
                field: row.get(f"soil_areas__{field}", "") or ""
                for field in SoilComparisonLevel.SOIL_SERIES.fields + ("soil_name",)
            }
            profile["soil_areas"].append(
                SoilAreaProfile(**values, area_sq_m=row["area_sq_m"])
            )
        return [
            MunicipalitySoilProfile(
                **{
                    **profile,
                    "soil_areas": tuple(profile["soil_areas"]),
                }
            )
            for profile in profiles_by_code.values()
        ]

    @staticmethod
    def get_soil_area_summaries(
        aggregation: MunicipalitySoilAggregation, fields: list[str]
    ):
        """指定した分類列ごとに面積を合計して返す。"""
        return (
            aggregation.soil_areas.values(*fields)
            .annotate(area_sq_m=Sum("area_sq_m"))
            .order_by("-area_sq_m", *fields)
        )

    @staticmethod
    def get_national_soil_group_areas(
        soil_dataset: SoilMapDataset,
        boundary_dataset: MunicipalityBoundaryDataset,
    ):
        """同じデータ版で集計した全国の土壌群別面積を返す。"""
        return (
            MunicipalitySoilArea.objects.filter(
                aggregation__soil_dataset=soil_dataset,
                aggregation__boundary_dataset=boundary_dataset,
            )
            .values("soil_group_code")
            .annotate(area_sq_m=Sum("area_sq_m"))
            .order_by("-area_sq_m", "soil_group_code")
        )
