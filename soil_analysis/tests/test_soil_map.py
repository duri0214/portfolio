import tempfile
import zipfile
from datetime import date
from pathlib import Path

import shapefile
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from soil_analysis.domain.service.soil_classification import SoilClassificationService
from soil_analysis.domain.service.soil_map_import import (
    SoilMapImportError,
    SoilMapImportService,
)
from soil_analysis.models import (
    MunicipalityBoundaryDataset,
    ShapeImportJob,
    SoilMapDataset,
    SoilMapPolygon,
)


class SoilMapImportServiceTest(TestCase):
    def test_import_soil_map_from_zip_stores_all_polygons_and_activates_the_new_dataset(
        self,
    ):
        """
        シナリオ:
        - 入力: JGD_2000・必須属性を含む全国土壌図形式のZIP。
        - 処理: SoilMapImportServiceでZIPを取り込む。
        - 期待値: Polygonを保存し、新しいデータ版だけが有効になること。
        """
        with tempfile.TemporaryDirectory() as directory:
            zip_path = self._create_zip_file(
                Path(directory),
                dbf_encoding="cp932",
                include_cpg=False,
                include_empty_record=True,
            )

            dataset = SoilMapImportService.import_soil_map_from_zip(zip_path)

        self.assertTrue(dataset.is_active)
        self.assertEqual(dataset.feature_count, 49)
        self.assertEqual(dataset.excluded_feature_count, 1)
        self.assertEqual(SoilMapPolygon.objects.filter(dataset=dataset).count(), 49)
        self.assertEqual(SoilMapPolygon.objects.first().prefecture_code, "02")

    def test_prefecture_zip_is_rejected_before_it_creates_a_dataset(self):
        """
        シナリオ:
        - 入力: 全国47都道府県を含まないShape ZIP。
        - 処理: SoilMapImportServiceでZIPを取り込む。
        - 期待値: データ版とPolygonを保存せず、取込エラーになること。
        """
        with tempfile.TemporaryDirectory() as directory:
            zip_path = self._create_zip_file(
                Path(directory), include_national_coverage=False
            )

            with self.assertRaisesRegex(SoilMapImportError, "全国版"):
                SoilMapImportService.import_soil_map_from_zip(zip_path)

        self.assertEqual(SoilMapDataset.objects.count(), 0)
        self.assertEqual(SoilMapPolygon.objects.count(), 0)

    def test_invalid_zip_file_keeps_the_current_dataset_active(self):
        """
        シナリオ:
        - 入力: 既に有効なデータ版と、座標系が異なるZIP。
        - 処理: 不正なZIPを取り込む。
        - 期待値: 取込エラーとなり、既存の有効版が維持されること。
        """
        current = SoilMapDataset.objects.create(
            source_file_name="current.zip",
            source_sha256="0" * 64,
            source_crs="JGD_2000",
            feature_count=1,
            is_active=True,
            imported_at="2026-01-01T00:00:00+09:00",
        )
        with tempfile.TemporaryDirectory() as directory:
            zip_path = self._create_zip_file(Path(directory), crs="WGS_1984")

            with self.assertRaises(SoilMapImportError):
                SoilMapImportService.import_soil_map_from_zip(zip_path)

        current.refresh_from_db()
        self.assertTrue(current.is_active)
        self.assertEqual(SoilMapDataset.objects.filter(is_active=True).count(), 1)

    def test_zip_slip_path_is_rejected_before_it_creates_a_dataset(self):
        """
        シナリオ:
        - 入力: Shapeファイルと、展開先の親ディレクトリを指すパスを含むZIP。
        - 処理: SoilMapImportServiceでZIPを取り込む。
        - 期待値: データ版とPolygonを保存せず、取込エラーになること。
        """
        with tempfile.TemporaryDirectory() as directory:
            zip_path = self._create_zip_file(Path(directory))
            with zipfile.ZipFile(zip_path, "a") as zip_file:
                zip_file.writestr("../outside.txt", "unsafe")

            with self.assertRaisesRegex(SoilMapImportError, "展開できないパス"):
                SoilMapImportService.import_soil_map_from_zip(zip_path)

        self.assertEqual(SoilMapDataset.objects.count(), 0)
        self.assertEqual(SoilMapPolygon.objects.count(), 0)

    @staticmethod
    def _create_zip_file(
        directory: Path,
        crs: str = "GCS_JGD_2000",
        dbf_encoding: str = "utf-8",
        include_cpg: bool = True,
        include_empty_record: bool = False,
        include_national_coverage: bool = True,
    ) -> Path:
        shape_path = directory / "national.shp"
        writer = shapefile.Writer(str(shape_path), encoding=dbf_encoding)
        writer.field("Pref_JCD", "C")
        writer.field("SG_CD", "C")
        writer.field("SSbG_CD", "C")
        writer.field("SSerGrCD", "C")
        writer.field("SoilName", "C", size=100)
        writer.poly([[[140.7, 40.7], [140.8, 40.7], [140.8, 40.8], [140.7, 40.7]]])
        writer.record("02", "A", "A1", "A11", "黒ボク土")
        writer.poly([[[140.8, 40.7], [140.9, 40.7], [140.9, 40.8], [140.8, 40.7]]])
        writer.record("02", "A", "A1", "A11", "黒ボク土")
        writer.poly([[[140.9, 40.7], [141.0, 40.7], [141.0, 40.8], [140.9, 40.7]]])
        writer.record("02", "B", "B1", "B11", "褐色森林土")
        if include_empty_record:
            writer.poly(
                [
                    [
                        [133.5, 33.7],
                        [133.6, 33.7],
                        [133.6, 33.8],
                        [133.5, 33.7],
                    ]
                ]
            )
            writer.record("39", "", "", "", "")
        if include_national_coverage:
            for prefecture_code in range(1, 48):
                if prefecture_code == 2:
                    continue
                writer.poly(
                    [
                        [
                            [140.0, 35.0],
                            [140.1, 35.0],
                            [140.1, 35.1],
                            [140.0, 35.0],
                        ]
                    ]
                )
                writer.record(f"{prefecture_code:02d}", "C", "C1", "C11", "soil")
        writer.close()
        shape_path.with_suffix(".prj").write_text(crs, encoding="utf-8")
        if include_cpg:
            shape_path.with_suffix(".cpg").write_text(
                dbf_encoding.upper(), encoding="ascii"
            )
        zip_path = directory / "national.zip"
        with zipfile.ZipFile(zip_path, "w") as zip_file:
            for suffix in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                member_path = shape_path.with_suffix(suffix)
                if member_path.is_file():
                    zip_file.write(member_path, f"national{suffix}")
        return zip_path


class SoilClassificationServiceTest(TestCase):
    def test_soil_name_removes_empty_parentheses(self):
        """
        シナリオ:
        - 入力: 空の括弧を含む土壌名。
        - 処理: 画面表示用の土壌名を正規化する。
        - 期待値: 空の括弧を除いた名称になること。
        """
        self.assertEqual(
            SoilClassificationService.normalize_soil_name("細粒質（）灰色低地土"),
            "細粒質灰色低地土",
        )

    def test_soil_group_code_is_converted_to_a_readable_name(self):
        """
        シナリオ:
        - 入力: 土壌群コード D6。
        - 処理: 画面表示用の土壌群名と解説URLを取得する。
        - 期待値: アロフェン質黒ボク土と対応する解説URLを返すこと。
        """
        self.assertEqual(
            SoilClassificationService.get_soil_group_name("D6"), "アロフェン質黒ボク土"
        )
        self.assertEqual(
            SoilClassificationService.get_soil_group_url("D6"),
            "https://soil-inventory.rad.naro.go.jp/explain/D6.html",
        )
        self.assertIn("火山灰", SoilClassificationService.get_soil_group_summary("D6"))


class ShapeImportJobViewTest(TestCase):
    def test_soil_map_upload_creates_a_job_and_steps_until_the_dataset_is_active(self):
        """
        シナリオ:
        - 入力: 管理者と全国47都道府県を含む土壌図Shape ZIP。
        - 処理: ZIPをアップロードしてから、step APIを完了まで呼び出す。
        - 期待値: 元の都道府県を保ったままジョブ作成へ戻り、段階取込の完了後に新しいデータ版が有効になって土壌分析へ戻るリンクが表示される。
        """
        administrator = get_user_model().objects.create_superuser(
            username="administrator", password="password", email="admin@example.com"
        )
        self.client.force_login(administrator)
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            zip_path = SoilMapImportServiceTest._create_zip_file(directory_path)
            with self.settings(MEDIA_ROOT=directory_path / "media"):
                response = self.client.post(
                    f"{reverse('soil:soil_map_upload')}?return_prefecture=2",
                    {"file": SimpleUploadedFile(zip_path.name, zip_path.read_bytes())},
                )
                self.assertEqual(response.status_code, 302)
                job = ShapeImportJob.objects.get()
                expected_management_url = (
                    f"{reverse('soil:soil_map_upload')}?import_job={job.pk}"
                    "&return_prefecture=2"
                )
                self.assertEqual(response["Location"], expected_management_url)
                response = self.client.get(expected_management_url)
                self.assertContains(response, 'data-refresh-after-complete="true"')

                for _ in range(3):
                    response = self.client.post(
                        reverse("soil:shape_import_job_step", args=[job.pk])
                    )
                    self.assertEqual(response.status_code, 200)

                job.refresh_from_db()
                self.assertEqual(job.status, ShapeImportJob.Status.COMPLETED)
                self.assertEqual(job.processed_record_count, 49)
                self.assertTrue(job.soil_dataset.is_active)
                self.assertEqual(job.soil_dataset.feature_count, 49)

                response = self.client.get(expected_management_url)
                self.assertContains(response, 'id="return-to-soil-analysis"')
                self.assertContains(response, 'data-refresh-after-complete="false"')
                self.assertLess(
                    response.content.index(b'id="return-to-soil-analysis"'),
                    response.content.index(b'id="shape-import-progress"'),
                )
                self.assertContains(
                    response,
                    f"{reverse('soil:prefecture_detail', args=[2])}#soil-analysis",
                )


class SoilMapUploadViewTest(TestCase):
    def test_only_superuser_can_open_soil_map_upload_form(self):
        """
        シナリオ:
        - 入力: 一般ユーザーとスーパーユーザーのログイン状態。
        - 処理: 土壌図ZIP取込画面へGETする。
        - 期待値: 一般ユーザーは403、スーパーユーザーはフォームを表示できること。
        """
        user_model = get_user_model()
        user = user_model.objects.create_user(username="operator", password="password")
        self.client.force_login(user)
        response = self.client.get(reverse("soil:soil_map_upload"))
        self.assertEqual(response.status_code, 403)

        administrator = user_model.objects.create_superuser(
            username="administrator", password="password", email="admin@example.com"
        )
        self.client.force_login(administrator)
        response = self.client.get(
            f"{reverse('soil:soil_map_upload')}?return_prefecture=2"
        )
        self.assertContains(response, "地図データを管理")
        self.assertContains(response, 'id="return-to-soil-analysis"')
        self.assertContains(
            response,
            f'href="{reverse("soil:prefecture_detail", args=[2])}#soil-analysis"',
        )
        self.assertContains(response, reverse("soil:municipality_boundary_upload"))
        self.assertContains(response, reverse("soil:municipality_soil_recalculate"))
        self.assertContains(
            response,
            f'action="{reverse("soil:soil_map_upload")}?return_prefecture=2"',
        )
        self.assertContains(
            response,
            f'action="{reverse("soil:municipality_boundary_upload")}?return_prefecture=2"',
        )
        self.assertContains(
            response,
            f'action="{reverse("soil:municipality_soil_recalculate")}?return_prefecture=2"',
        )
        self.assertContains(response, "全国_20.zip")
        self.assertContains(response, "N03-YYYY0101_GML.zip")
        self.assertContains(response, "市区町村別の土壌構成を再計算")
        self.assertContains(response, 'id="municipality-soil-recalculation-form"')
        self.assertContains(response, 'id="shape-import-progress"')
        self.assertContains(response, 'id="shape-import-bar"')
        self.assertNotContains(
            response, 'id="municipality-soil-recalculation-progress"'
        )
        self.assertContains(
            response,
            'class="fas fa-layer-group me-1 text-primary" aria-hidden="true"',
        )
        self.assertContains(
            response,
            'class="fas fa-map me-1 text-primary" aria-hidden="true"',
        )
        self.assertContains(response, "を重ね、市区町村ごとの土壌種別面積と構成比")
        self.assertContains(response, "土壌構成を再計算")
        self.assertNotContains(response, "直接ダウンロード")

    def test_recalculation_button_requires_both_active_datasets(self):
        """
        シナリオ:
        - 入力: 管理者と、未登録・片方のみ有効・両方有効な全国土壌図と市区町村境界。
        - 処理: 各状態で地図データ管理画面を開く。
        - 期待値: どちらかが不足する間は再計算ボタンが無効で、不足データが表示され、両方が有効なときだけ押せること。
        """
        administrator = get_user_model().objects.create_superuser(
            username="soil-admin", password="password", email="admin@example.com"
        )
        self.client.force_login(administrator)
        management_url = reverse("soil:soil_map_upload")

        response = self.client.get(management_url)
        self.assertEqual(
            response.content.count(
                b'<span class="badge text-bg-primary me-1">STEP 1</span>'
            ),
            2,
        )
        self.assertContains(response, "STEP 2")
        self.assertContains(
            response, "初回はSTEP 1の二つを順に登録してから実行します。"
        )
        self.assertContains(
            response, 'disabled aria-describedby="recalculation-prerequisites"'
        )
        self.assertContains(response, "全国土壌図、市区町村境界")

        soil_dataset = SoilMapDataset.objects.create(
            source_file_name="全国_20.zip",
            source_sha256="a" * 64,
            source_crs="GCS_JGD_2000",
            feature_count=1,
            is_active=True,
            imported_at=timezone.now(),
        )
        response = self.client.get(management_url)
        self.assertContains(
            response, 'disabled aria-describedby="recalculation-prerequisites"'
        )
        self.assertContains(response, "不足している有効データ: 市区町村境界")

        boundary_dataset = MunicipalityBoundaryDataset.objects.create(
            source_file_name="N03-20240101_GML.zip",
            source_sha256="b" * 64,
            source_crs="GCS_JGD_2011",
            source_date=date(2024, 1, 1),
            feature_count=1,
            municipality_count=1,
            is_active=True,
            imported_at=timezone.now(),
        )
        response = self.client.get(management_url)
        self.assertNotContains(
            response, 'disabled aria-describedby="recalculation-prerequisites"'
        )
        self.assertNotContains(response, "recalculation-prerequisites")

        soil_dataset.is_active = False
        soil_dataset.save(update_fields=["is_active"])
        response = self.client.get(management_url)
        self.assertContains(
            response, 'disabled aria-describedby="recalculation-prerequisites"'
        )
        self.assertContains(response, "不足している有効データ: 全国土壌図")
