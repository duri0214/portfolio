import json
import tempfile
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

import shapefile
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from soil_analysis.domain.service.municipality_boundary_import import (
    MunicipalityBoundaryImportService,
)
from soil_analysis.domain.service.municipality_soil_aggregation import (
    MunicipalitySoilAggregationService,
)
from soil_analysis.domain.service.municipality_soil_map import (
    MunicipalitySoilMapService,
)
from soil_analysis.domain.service.shape_import_job import ShapeImportJobService
from soil_analysis.models import (
    MunicipalityBoundary,
    MunicipalityBoundaryDataset,
    MunicipalitySoilAggregation,
    MunicipalitySoilArea,
    ShapeImportJob,
    SoilMapDataset,
    SoilMapPolygon,
)


class MunicipalityBoundaryImportServiceTest(TestCase):
    def test_import_boundary_from_zip_stores_all_municipalities_and_activates_dataset(
        self,
    ):
        """
        シナリオ:
        - 入力: N03_001、N03_004、N03_007とJGD_2011を持つ全国行政区域Shape ZIP。
        - 処理: MunicipalityBoundaryImportServiceでZIPを取り込む。
        - 期待値: 47都道府県の市区町村境界を保存し、新しいデータ版が有効になること。
        """
        with tempfile.TemporaryDirectory() as directory:
            dataset = MunicipalityBoundaryImportService.import_boundary_from_zip(
                self._create_boundary_zip(Path(directory))
            )

        self.assertTrue(dataset.is_active)
        self.assertEqual(dataset.source_date, date(2024, 1, 1))
        self.assertEqual(dataset.municipality_count, 47)
        self.assertEqual(dataset.feature_count, 47)
        self.assertEqual(dataset.municipalities.count(), 47)
        self.assertEqual(
            dataset.municipalities.get(municipality_code="02001").name, "青森市"
        )

    def test_import_boundary_from_zip_uses_municipality_shape_when_prefecture_shape_is_also_included(
        self,
    ):
        """
        シナリオ:
        - 入力: 市区町村境界Shapeと都道府県境界Shapeを同梱した国土数値情報N03の全国ZIP。
        - 処理: MunicipalityBoundaryImportServiceでZIPを取り込む。
        - 期待値: N03_007を持つ市区町村境界Shapeだけを選び、全国の市区町村境界を保存すること。
        """
        with tempfile.TemporaryDirectory() as directory:
            dataset = MunicipalityBoundaryImportService.import_boundary_from_zip(
                self._create_boundary_zip(
                    Path(directory), include_prefecture_shape=True
                )
            )

        self.assertEqual(dataset.municipality_count, 47)
        self.assertEqual(dataset.feature_count, 47)
        self.assertEqual(
            dataset.municipalities.get(municipality_code="02001").name, "青森市"
        )

    @staticmethod
    def _create_boundary_zip(
        directory: Path, include_prefecture_shape: bool = False
    ) -> Path:
        shape_path = directory / "municipality.shp"
        writer = shapefile.Writer(str(shape_path), encoding="utf-8")
        writer.field("N03_001", "C", size=40)
        writer.field("N03_004", "C", size=80)
        writer.field("N03_007", "C", size=5)
        for prefecture_code in range(1, 48):
            lng = 100 + prefecture_code
            writer.poly([_square(lng, 30, lng + 0.5, 30.5)])
            municipality_name = (
                "青森市" if prefecture_code == 2 else f"市区町村{prefecture_code}"
            )
            writer.record("都道府県", municipality_name, f"{prefecture_code:02d}001")
        writer.close()
        shape_path.with_suffix(".prj").write_text("GCS_JGD_2011", encoding="utf-8")
        shape_path.with_suffix(".cpg").write_text("UTF-8", encoding="ascii")
        zip_path = directory / "N03-20240101_GML.zip"
        with zipfile.ZipFile(zip_path, "w") as zip_file:
            for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                zip_file.write(shape_path.with_suffix(suffix), f"municipality{suffix}")
            if include_prefecture_shape:
                prefecture_shape_path = directory / "municipality_prefecture.shp"
                prefecture_writer = shapefile.Writer(
                    str(prefecture_shape_path), encoding="utf-8"
                )
                prefecture_writer.field("N03_001", "C", size=40)
                prefecture_writer.field("N03_004", "C", size=80)
                prefecture_writer.field("N03_007", "C", size=5)
                prefecture_writer.poly([_square(140, 30, 141, 31)])
                prefecture_writer.record("都道府県", "都道府県", "01000")
                prefecture_writer.close()
                prefecture_shape_path.with_suffix(".prj").write_text(
                    "GCS_JGD_2011", encoding="utf-8"
                )
                prefecture_shape_path.with_suffix(".cpg").write_text(
                    "UTF-8", encoding="ascii"
                )
                for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                    zip_file.write(
                        prefecture_shape_path.with_suffix(suffix),
                        f"municipality_prefecture{suffix}",
                    )
        return zip_path


class MunicipalityBoundaryImportJobServiceTest(TestCase):
    def test_boundary_job_merges_features_and_activates_the_dataset(self):
        """
        シナリオ:
        - 入力: 全国47都道府県を含む市区町村境界Shape ZIP。
        - 処理: 境界取込ジョブの各ステップを完了まで実行する。
        - 期待値: 市区町村境界を段階的に保存し、完了時に新しい全国版を有効化する。
        """
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            zip_path = MunicipalityBoundaryImportServiceTest._create_boundary_zip(
                directory_path
            )
            with self.settings(MEDIA_ROOT=directory_path / "media"):
                job = ShapeImportJobService.create_job(
                    ShapeImportJob.DatasetType.MUNICIPALITY_BOUNDARY,
                    SimpleUploadedFile(zip_path.name, zip_path.read_bytes()),
                )
                for _ in range(3):
                    job = ShapeImportJobService.process_next_step(job.pk)

                self.assertEqual(job.status, ShapeImportJob.Status.COMPLETED)
                self.assertEqual(job.processed_record_count, 47)
                self.assertTrue(job.boundary_dataset.is_active)
                self.assertEqual(job.boundary_dataset.municipality_count, 47)


class MunicipalitySoilAggregationServiceTest(TestCase):
    def setUp(self):
        self.soil_dataset = SoilMapDataset.objects.create(
            source_file_name="全国_20.zip",
            source_sha256="a" * 64,
            source_crs="GCS_JGD_2000",
            feature_count=48,
            is_active=True,
            imported_at=timezone.now(),
        )
        self.boundary_dataset = MunicipalityBoundaryDataset.objects.create(
            source_file_name="N03-20240101_GML.zip",
            source_sha256="b" * 64,
            source_crs="GCS_JGD_2011",
            source_date=date(2024, 1, 1),
            feature_count=48,
            municipality_count=48,
            is_active=True,
            imported_at=timezone.now(),
        )
        self._create_national_test_data()

    def test_recalculate_stores_intersection_areas_and_classification_hierarchy(self):
        """
        シナリオ:
        - 入力: 全国47都道府県の境界と土壌図、青森県内を二つに分けた土壌Polygon。
        - 処理: 市区町村別の交差面積を再計算する。
        - 期待値: 全市区町村の集計と、土壌群から土壌名までの面積内訳が保存されること。
        """
        municipality_count = (
            MunicipalitySoilAggregationService.recalculate_active_datasets()
        )

        aggregation = MunicipalitySoilAggregation.objects.get(
            municipality__municipality_code="02201"
        )
        soil_area = aggregation.soil_areas.get(soil_name="黒ボク土")
        self.assertEqual(municipality_count, 48)
        self.assertGreater(aggregation.classified_area_sq_m, 0)
        self.assertAlmostEqual(
            aggregation.classified_area_sq_m,
            aggregation.municipality_area_sq_m,
            delta=1,
        )
        self.assertAlmostEqual(
            soil_area.area_sq_m, aggregation.classified_area_sq_m, delta=1
        )
        self.assertEqual(soil_area.soil_group_code, "A")
        self.assertEqual(soil_area.soil_subgroup_code, "A1")
        self.assertEqual(soil_area.soil_series_code, "A11")

    def test_prefecture_detail_tab_and_municipality_page_display_soil_aggregation(
        self,
    ):
        """
        シナリオ:
        - 入力: 再計算済みの青森市土壌面積と、同じ市区町村に属する別土壌図版の比較データ。
        - 処理: ホーム、都道府県詳細、市区町村詳細と旧土壌都道府県URLをGETする。
        - 期待値: ホームは天気・商圏だけを表示し、共通詳細の土壌分析タブから市区町村、構成比、他都道府県との類似比較、代表地点を指定した農研機構地図を確認でき、削除済みの旧URLは404になること。
        """
        MunicipalitySoilAggregationService.recalculate_active_datasets()
        self.assertEqual(
            MunicipalitySoilMapService.build_municipality_context("02201", "group")[
                "candidate_count"
            ],
            46,
        )

        other_soil_dataset = SoilMapDataset.objects.create(
            source_file_name="別版_20.zip",
            source_sha256="c" * 64,
            source_crs="GCS_JGD_2000",
            feature_count=1,
            is_active=False,
            imported_at=timezone.now(),
        )
        other_version_aggregation = MunicipalitySoilAggregation.objects.create(
            soil_dataset=other_soil_dataset,
            boundary_dataset=self.boundary_dataset,
            municipality=MunicipalityBoundary.objects.get(
                dataset=self.boundary_dataset,
                municipality_code="03001",
            ),
            municipality_area_sq_m=20_000_000,
            classified_area_sq_m=20_000_000,
            unclassified_area_sq_m=0,
            calculated_at=timezone.now(),
        )
        MunicipalitySoilArea.objects.create(
            aggregation=other_version_aggregation,
            soil_group_code="A",
            soil_subgroup_code="A1",
            soil_series_code="A11",
            soil_name="黒ボク土",
            area_sq_m=20_000_000,
        )
        self.assertEqual(
            MunicipalitySoilMapService.build_municipality_context("02201", "group")[
                "candidate_count"
            ],
            46,
        )

        home_response = self.client.get(reverse("soil:home"))
        prefecture_response = self.client.get(
            reverse("soil:prefecture_detail", kwargs={"prefecture_id": 2})
        )
        legacy_response = self.client.get("/soil_analysis/soil-map/prefecture/2")
        municipality_response = self.client.get(
            reverse(
                "soil:soil_map_municipality",
                kwargs={"municipality_code": "02201"},
            )
        )

        self.assertContains(home_response, "日本地図の天気・商圏")
        self.assertContains(home_response, "地図から都道府県を選択")
        self.assertContains(home_response, "soil-availability-detail")
        self.assertContains(home_response, "soil-availability-map-data")
        self.assertContains(
            home_response, "/soil_analysis/prefecture/999/detail#soil-analysis"
        )
        self.assertEqual(
            home_response.context["soil_availability_by_prefecture"]["02"]["status"],
            "ready",
        )
        self.assertContains(prefecture_response, "地域分析")
        self.assertContains(prefecture_response, "土壌分析")
        self.assertContains(
            prefecture_response,
            '<button class="btn btn-sm btn-outline-secondary" type="button" disabled>地図データを管理</button>',
        )
        self.assertContains(prefecture_response, "青森市")
        self.assertContains(
            prefecture_response,
            reverse(
                "soil:soil_map_municipality", kwargs={"municipality_code": "02201"}
            ),
        )
        self.assertEqual(legacy_response.status_code, 404)
        self.assertContains(municipality_response, "主な土壌タイプ")
        self.assertContains(municipality_response, "構成比 ▼")
        self.assertContains(municipality_response, "黒ボク土")
        self.assertContains(municipality_response, "構成比")
        self.assertContains(
            municipality_response,
            "lat=30.250000&amp;lng=140.250000&amp;zoom=12",
        )
        self.assertContains(municipality_response, "農研機構の地点指定地図を開く")
        self.assertContains(municipality_response, "土壌構成が近い他都道府県の市区町村")
        self.assertContains(municipality_response, "市区町村3")
        self.assertContains(municipality_response, "類似度")
        self.assertContains(municipality_response, "青森市（%）")
        self.assertContains(municipality_response, "比較先（%）")
        self.assertContains(municipality_response, "差（pt）")
        self.assertContains(municipality_response, "青森市の未分類率: 0.0%")
        self.assertNotContains(municipality_response, "弘前市")
        self.assertContains(
            municipality_response,
            f"{reverse('soil:prefecture_detail', kwargs={'prefecture_id': 2})}#soil-analysis",
        )
        administrator = get_user_model().objects.create_superuser(
            username="soil-prefecture-admin",
            password="password",
            email="soil-prefecture-admin@example.com",
        )
        self.client.force_login(administrator)
        admin_prefecture_response = self.client.get(
            reverse("soil:prefecture_detail", kwargs={"prefecture_id": 2})
        )
        self.assertContains(
            admin_prefecture_response,
            f'href="{reverse("soil:soil_map_upload")}?return_prefecture=2">地図データを管理</a>',
        )
        name_comparison_response = self.client.get(
            reverse(
                "soil:soil_map_municipality",
                kwargs={"municipality_code": "02201"},
            ),
            {"similarity_level": "name"},
        )
        self.assertContains(name_comparison_response, 'value="name" selected')
        self.assertContains(name_comparison_response, "土壌名")

    def test_missing_boundary_notice_shows_registration_steps_and_admin_link(self):
        """
        シナリオ:
        - 入力: 市区町村境界データが無効で、全国土壌図は登録済みの状態。
        - 処理: 一般利用者と管理者が都道府県詳細の土壌分析タブを開く。
        - 期待値: 必要なZIP名と土壌構成の再計算手順が表示され、一般利用者には管理者への依頼方法、管理者には登録画面へのリンクが表示されること。
        """
        self.boundary_dataset.is_active = False
        self.boundary_dataset.save(update_fields=["is_active"])
        detail_url = reverse("soil:prefecture_detail", kwargs={"prefecture_id": 2})

        response = self.client.get(detail_url)

        self.assertContains(response, "市区町村境界データの登録が必要です")
        self.assertContains(response, "N03-YYYY0101_GML.zip")
        self.assertContains(response, "「土壌構成を再計算」を実行")
        self.assertContains(response, "管理者にこのデータの登録を依頼してください")
        self.assertContains(
            response,
            'class="btn btn-sm btn-outline-secondary" type="button" disabled',
        )

        administrator = get_user_model().objects.create_superuser(
            username="soil-admin", password="password", email="admin@example.com"
        )
        self.client.force_login(administrator)
        response = self.client.get(detail_url)

        self.assertContains(
            response,
            f"{reverse('soil:soil_map_upload')}?return_prefecture=2",
        )
        self.assertContains(response, "地図データを管理")

    def test_missing_soil_map_notice_shows_registration_steps_and_admin_link(self):
        """
        シナリオ:
        - 入力: 全国土壌図が無効で、市区町村境界データは登録済みの状態。
        - 処理: 一般利用者と管理者が都道府県詳細の土壌分析タブを開く。
        - 期待値: 全国土壌図の登録先、ZIP名、再計算手順が表示され、管理者には戻り先県付きの登録画面リンクが表示されること。
        """
        self.soil_dataset.is_active = False
        self.soil_dataset.save(update_fields=["is_active"])

        detail_url = reverse("soil:prefecture_detail", kwargs={"prefecture_id": 2})
        response = self.client.get(detail_url)

        self.assertContains(response, "全国土壌図の登録が必要です")
        self.assertContains(response, "全国_20.zip")
        self.assertContains(response, "「土壌構成を再計算」を実行")
        self.assertContains(response, "管理者にこのデータの登録を依頼してください")

        administrator = get_user_model().objects.create_superuser(
            username="soil-map-admin", password="password", email="admin@example.com"
        )
        self.client.force_login(administrator)
        response = self.client.get(detail_url)

        self.assertContains(
            response,
            f"{reverse('soil:soil_map_upload')}?return_prefecture=2",
        )
        self.assertContains(response, "地図データを管理")

    def test_recalculating_municipality_areas_streams_counts_and_returns_to_soil_analysis(
        self,
    ):
        """
        シナリオ:
        - 入力: 全国土壌図と市区町村境界が登録済みで、戻り先の都道府県が指定された状態。
        - 処理: 管理者が市区町村別の土壌構成を再計算し、進捗ストリームを受け取る。
        - 期待値: 市区町村ごとの処理数が配信され、完了時に件数付きで元の土壌分析タブへ戻ること。
        """
        administrator = get_user_model().objects.create_superuser(
            username="soil-area-admin",
            password="password",
            email="admin@example.com",
        )
        self.client.force_login(administrator)

        response = self.client.post(
            f"{reverse('soil:municipality_soil_recalculate')}?return_prefecture=2",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.assertEqual(response.status_code, 200)
        events = [json.loads(line) for line in response.streaming_content]
        self.assertEqual(events[0]["status"], "running")
        self.assertEqual(events[0]["processed_count"], 0)
        self.assertEqual(events[0]["total_count"], 48)
        self.assertEqual(events[-1]["status"], "completed")
        self.assertEqual(events[-1]["processed_count"], 48)
        self.assertEqual(
            events[-1]["redirect_url"],
            f"{reverse('soil:prefecture_detail', kwargs={'prefecture_id': 2})}"
            "?soil_recalculated=48#soil-analysis",
        )

    def test_recalculation_stream_reports_server_failure_as_stopped(self):
        """
        シナリオ:
        - 入力: 再計算ストリーム中に予期しないサーバー例外が発生する状態。
        - 処理: 管理者がAJAXで再計算を開始し、応答ストリームを最後まで読む。
        - 期待値: 失敗イベントと停止理由が返り、計算中のまま完了扱いにならないこと。
        """
        administrator = get_user_model().objects.create_superuser(
            username="soil-area-failure-admin",
            password="password",
            email="admin@example.com",
        )
        self.client.force_login(administrator)

        with self.assertLogs("soil_analysis.views", level="ERROR"):
            patcher = patch(
                "soil_analysis.views.MunicipalitySoilAggregationService.recalculate_with_progress",
                side_effect=RuntimeError("database lock timeout"),
            )
            with patcher:
                response = self.client.post(
                    reverse("soil:municipality_soil_recalculate"),
                    HTTP_X_REQUESTED_WITH="XMLHttpRequest",
                )
                events = [json.loads(line) for line in response.streaming_content]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(events[-1]["status"], "failed")
        self.assertIn("停止しました", events[-1]["message"])

    def _create_national_test_data(self):
        for prefecture_code in range(1, 48):
            code = f"{prefecture_code:02d}"
            lng = 100 + prefecture_code
            if prefecture_code == 2:
                self._create_boundary("02201", "青森市", 140, 30, 140.5, 30.5)
                self._create_boundary("02202", "弘前市", 140.5, 30, 141, 30.5)
                self._create_soil_polygon(
                    code, "A", "A1", "A11", "黒ボク土", 140, 30, 140.5, 30.5
                )
                self._create_soil_polygon(
                    code, "B", "B1", "B11", "褐色森林土", 140.5, 30, 141, 30.5
                )
                continue
            self._create_boundary(
                f"{code}001", f"市区町村{prefecture_code}", lng, 30, lng + 0.5, 30.5
            )
            self._create_soil_polygon(
                code, "C", "C1", "C11", "土壌", lng, 30, lng + 0.5, 30.5
            )

    def _create_boundary(self, code, name, min_lng, min_lat, max_lng, max_lat):
        MunicipalityBoundary.objects.create(
            dataset=self.boundary_dataset,
            prefecture_code=code[:2],
            municipality_code=code,
            name=name,
            coordinates=[[_square(min_lng, min_lat, max_lng, max_lat)]],
            min_lng=min_lng,
            min_lat=min_lat,
            max_lng=max_lng,
            max_lat=max_lat,
        )

    def _create_soil_polygon(
        self,
        prefecture_code,
        group_code,
        subgroup_code,
        series_code,
        soil_name,
        min_lng,
        min_lat,
        max_lng,
        max_lat,
    ):
        SoilMapPolygon.objects.create(
            dataset=self.soil_dataset,
            prefecture_code=prefecture_code,
            soil_group_code=group_code,
            soil_subgroup_code=subgroup_code,
            soil_series_code=series_code,
            soil_name=soil_name,
            coordinates=[_square(min_lng, min_lat, max_lng, max_lat)],
            min_lng=min_lng,
            min_lat=min_lat,
            max_lng=max_lng,
            max_lat=max_lat,
        )


class MunicipalitySoilAvailabilityServiceTest(TestCase):
    def setUp(self):
        self.soil_dataset = SoilMapDataset.objects.create(
            source_file_name="soil.zip",
            source_sha256="c" * 64,
            source_crs="GCS_JGD_2000",
            feature_count=1,
            is_active=True,
            imported_at=timezone.now(),
        )
        self.boundary_dataset = MunicipalityBoundaryDataset.objects.create(
            source_file_name="N03-20240101_GML.zip",
            source_sha256="d" * 64,
            source_crs="GCS_JGD_2011",
            source_date=date(2024, 1, 1),
            feature_count=3,
            municipality_count=3,
            is_active=True,
            imported_at=timezone.now(),
        )
        self.municipalities = {}
        for code in ("11001", "11002", "12001"):
            self.municipalities[code] = MunicipalityBoundary.objects.create(
                dataset=self.boundary_dataset,
                prefecture_code=code[:2],
                municipality_code=code,
                name=code,
                coordinates=[],
                min_lng=0,
                min_lat=0,
                max_lng=1,
                max_lat=1,
            )

    def test_prefecture_status_distinguishes_complete_partial_and_pending(self):
        self._create_aggregation("11001")

        availability = MunicipalitySoilMapService.build_prefecture_availability()

        self.assertEqual(availability["11"]["status"], "partial")
        self.assertEqual(availability["11"]["boundary_count"], 2)
        self.assertEqual(availability["11"]["aggregated_count"], 1)
        self.assertEqual(availability["12"]["status"], "pending")
        self.assertNotIn("13", availability)

        self._create_aggregation("11002")
        availability = MunicipalitySoilMapService.build_prefecture_availability()
        self.assertEqual(availability["11"]["status"], "ready")

    def test_boundary_only_without_active_soil_dataset_is_pending(self):
        self.soil_dataset.is_active = False
        self.soil_dataset.save(update_fields=["is_active"])

        availability = MunicipalitySoilMapService.build_prefecture_availability()

        self.assertEqual(availability["11"]["status"], "pending")
        self.assertEqual(availability["11"]["aggregated_count"], 0)

    def test_no_active_boundary_dataset_returns_no_coverage(self):
        self.boundary_dataset.is_active = False
        self.boundary_dataset.save(update_fields=["is_active"])

        self.assertEqual(MunicipalitySoilMapService.build_prefecture_availability(), {})

    def _create_aggregation(self, municipality_code):
        MunicipalitySoilAggregation.objects.create(
            soil_dataset=self.soil_dataset,
            boundary_dataset=self.boundary_dataset,
            municipality=self.municipalities[municipality_code],
            municipality_area_sq_m=1,
            classified_area_sq_m=1,
            unclassified_area_sq_m=0,
            calculated_at=timezone.now(),
        )


def _square(min_lng, min_lat, max_lng, max_lat):
    return [
        [min_lng, min_lat],
        [min_lng, max_lat],
        [max_lng, max_lat],
        [max_lng, min_lat],
        [min_lng, min_lat],
    ]
