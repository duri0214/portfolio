from importlib import import_module
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import RequestFactory, SimpleTestCase

from lib.geo.valueobject.coord import GoogleMapsCoord
from soil_analysis.views import AssociatePictureAndLandResultView


class PrefectureRepresentativeLocationMigrationTest(SimpleTestCase):
    def test_migration_updates_existing_yamanashi_sample_land(self):
        """
        シナリオ:
        - 入力: 旧式の仮座標を持つ山梨県の代表圃場。
        - 処理: 代表圃場座標を更新するデータmigrationを実行する。
        - 期待値: 甲府の代表点へ更新され、圃場名にサンプルと表示されること。
        """
        migration = import_module(
            "soil_analysis.migrations.0030_update_prefecture_representative_land_locations"
        )
        land = SimpleNamespace(
            name="山梨県代表圃場01（ぶどう）",
            center="36.4500,134.3500",
            remark="prefecture_code=19; representative_crop_rank=1; source=fixtures",
        )
        queryset = Mock()
        queryset.filter.side_effect = lambda **filters: (
            [land] if filters["remark__contains"] == "prefecture_code=19" else []
        )
        land_model = SimpleNamespace(
            objects=SimpleNamespace(using=Mock(return_value=queryset))
        )
        apps = SimpleNamespace(get_model=Mock(return_value=land_model))
        schema_editor = SimpleNamespace(connection=SimpleNamespace(alias="default"))

        migration.update_prefecture_representative_land_locations(apps, schema_editor)

        self.assertEqual(land.center, "35.66488,138.56906")
        self.assertEqual(land.name, "【サンプル】山梨県代表圃場01（ぶどう）")
        self.assertIn("sample=true", land.remark)
        self.assertIn("coordinate_source=prefectural_office", land.remark)
        queryset.bulk_update.assert_called_once_with(
            [land], ["center", "name", "remark"]
        )


class AssociatePictureAndLandResultViewTest(SimpleTestCase):
    def test_result_shows_the_same_land_coordinate_as_the_google_maps_route(self):
        """
        シナリオ:
        - 入力: 圃場座標が35.66488,138.56906で、撮影地点が34.74424,137.64905のセッション。
        - 処理: 写真と圃場の紐づけ結果画面を表示する。
        - 期待値: 画面の圃場座標とGoogleマップの目的地が同じ座標になること。
        """
        photo_coordinate = "34.74424,137.64905"
        land_coordinate = "35.66488,138.56906"
        land = SimpleNamespace(
            name="【サンプル】山梨県代表圃場01（ぶどう）",
            area=11.0,
            owner=SimpleNamespace(username="sample-owner"),
            to_google=Mock(
                return_value=GoogleMapsCoord(latitude=35.66488, longitude=138.56906)
            ),
        )
        request = RequestFactory().get("/soil/picture/land/associate/result")
        request.session = {
            "photo_spot_coord": photo_coordinate,
            "nearest_land_id": 1001,
        }

        with patch(
            "soil_analysis.views.LandRepository.find_land_by_id", return_value=land
        ):
            response = AssociatePictureAndLandResultView.as_view()(request)
            response.render()

        page = response.content.decode()
        self.assertIn(f"位置: {land_coordinate}", page)
        self.assertIn(f"/{photo_coordinate}/{land_coordinate}/", page)
