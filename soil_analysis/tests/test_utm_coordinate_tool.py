from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from soil_analysis.domain.service.utm import to_utm, zone_for_coordinate
from soil_analysis.domain.valueobject.utm import GeographicCoordinate


class UtmCoordinateToolViewTest(TestCase):
    def setUp(self):
        self.url = reverse("soil:associate_picture_and_land")

    def test_page_shows_photo_and_utm_tools(self):
        """
        シナリオ:
        - 入力: 撮影地点と圃場の一覧を表示できる状態。
        - 操作: 位置ツールのページを開く。
        - 期待値: 写真の圃場検索とUTM座標ツールのタブ、UTMサンプルが表示される。
        """
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "写真から圃場を探す")
        self.assertContains(response, "UTM座標を使う")
        self.assertContains(response, "GPSウォッチのUTM")
        self.assertContains(response, "Googleマップで場所を選ぶ")
        self.assertContains(response, "UTM座標を読み上げる")
        self.assertContains(response, "utm-tool.js")
        self.assertEqual(len(response.context["utm_samples"]), 4)
        self.assertEqual(
            [sample["label"] for sample in response.context["utm_samples"]],
            ["東京タワー", "富士山頂", "金閣寺", "原爆ドーム"],
        )
        self.assertEqual(response.context["utm_input_mode"], "sample")
        self.assertEqual(response.context["selected_utm_sample_id"], "landmark-1")
        html = response.content.decode()
        self.assertRegex(
            html,
            r'<input[^>]+name="utm_sample_id"[^>]+checked(?:\s|>)',
        )
        self.assertNotRegex(html, r'<input[^>]+name="photo_spot"[^>]+checked')
        self.assertIn('id="utm-sample-mode-panel"', html)
        self.assertIn('id="utm-manual-mode-panel" hidden', html)

    @patch(
        "soil_analysis.views.AssociatePictureAndLandView.get_queryset", return_value=[]
    )
    @patch("soil_analysis.views.PhotoProcessingService.find_nearest_land")
    def test_photo_association_still_redirects_to_its_result(
        self, find_nearest_land, get_queryset
    ):
        """
        シナリオ:
        - 入力: 既存の撮影地点選択と、最寄り圃場サービスの結果。
        - 操作: 写真から圃場を探すフォームを送信する。
        - 期待値: 従来どおり結果画面へ遷移し、選択地点をセッションへ保存する。
        """
        find_nearest_land.return_value = SimpleNamespace(id=42)

        response = self.client.post(self.url, {"action": "associate", "photo_spot": 0})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response["Location"], reverse("soil:associate_picture_and_land_result")
        )
        self.assertEqual(self.client.session["nearest_land_id"], 42)
        self.assertEqual(self.client.session["photo_spot_coord"], "34.74424,137.64905")
        find_nearest_land.assert_called_once()
        self.assertEqual(find_nearest_land.call_args.args[1], [])

    def test_utm_input_converts_to_google_maps_coordinate(self):
        """
        シナリオ:
        - 入力: 静岡の撮影地点をゾーン53北半球のUTM座標へ変換した値。
        - 操作: UTMからGoogleマップへの変換を送信する。
        - 期待値: 元のWGS84緯度経度とGoogleマップへのリンクが表示される。
        """
        expected = GeographicCoordinate(longitude=137.64905, latitude=34.74424)
        zone = zone_for_coordinate(expected)
        utm = to_utm(expected, zone)

        response = self.client.post(
            self.url,
            {
                "action": "utm_to_map",
                "grid_zone_designator": "53S",
                "easting": utm.easting,
                "northing": utm.northing,
            },
        )

        self.assertEqual(response.status_code, 200)
        result = response.context["utm_to_map_result"]
        latitude, longitude = map(float, result["coordinate"].split(","))
        self.assertAlmostEqual(latitude, expected.latitude, places=6)
        self.assertAlmostEqual(longitude, expected.longitude, places=6)
        self.assertIn("google.com/maps/search/", result["map_url"])
        self.assertEqual(response.context["active_tab"], "utm")
        self.assertEqual(response.context["utm_input_mode"], "manual")

    def test_selected_landmark_sample_converts_without_manual_coordinates(self):
        """
        シナリオ:
        - 入力: 東京タワーのランドマークサンプルを選択した状態。
        - 操作: 選択したサンプルをGoogleマップで確認する。
        - 期待値: サーバー側でサンプル座標を解決し、手入力フォームを空のまま表示する。
        """
        response = self.client.post(
            self.url,
            {"action": "utm_sample_to_map", "utm_sample_id": "landmark-1"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["utm_input_mode"], "sample")
        self.assertEqual(response.context["selected_utm_sample_id"], "landmark-1")
        result = response.context["utm_to_map_result"]
        latitude, longitude = map(float, result["coordinate"].split(","))
        self.assertAlmostEqual(latitude, 35.6586, places=5)
        self.assertAlmostEqual(longitude, 139.7454, places=5)
        self.assertFalse(response.context["utm_to_map_form"].is_bound)
        self.assertIn('id="utm-manual-mode-panel" hidden', response.content.decode())

    def test_google_maps_coordinate_converts_to_utm(self):
        """
        シナリオ:
        - 入力: Googleマップ形式の静岡のWGS84緯度経度。
        - 操作: 緯度経度からUTMへの変換を送信する。
        - 期待値: 53Sと、GPS機器へ入力できる東距・北距が表示される。
        """
        coordinate = GeographicCoordinate(longitude=137.64905, latitude=34.74424)
        expected_zone = zone_for_coordinate(coordinate)
        expected_utm = to_utm(coordinate, expected_zone)

        response = self.client.post(
            self.url,
            {
                "action": "geographic_to_utm",
                "coordinates": f"{coordinate.latitude}, {coordinate.longitude}",
            },
        )

        self.assertEqual(response.status_code, 200)
        result = response.context["geographic_to_utm_result"]
        self.assertEqual(result["grid_zone_designator"], "53S")
        self.assertEqual(result["hemisphere_label"], "北半球")
        self.assertEqual(result["easting"], f"{round(expected_utm.easting):07d}")
        self.assertEqual(result["northing"], f"{round(expected_utm.northing):07d}")
        self.assertEqual(response.context["active_tab"], "utm")

    def test_google_maps_coordinate_form_rejects_an_invalid_coordinate_pair(self):
        """
        シナリオ:
        - 入力: 緯度と経度がカンマで分けられていない文字列。
        - 操作: Googleマップ座標からUTMへの変換を送信する。
        - 期待値: 変換せず、コピーした座標の入力形式を案内する。
        """
        response = self.client.post(
            self.url,
            {
                "action": "geographic_to_utm",
                "coordinates": "34.74424 137.64905",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["geographic_to_utm_form"].errors)
        self.assertNotIn("geographic_to_utm_result", response.context)
        self.assertEqual(response.context["active_tab"], "utm")

    def test_utm_input_rejects_a_grid_band_that_does_not_match_the_coordinate(self):
        """
        シナリオ:
        - 入力: 53Sの座標値に、同じ半球だが異なる緯度帯の53Tを指定する。
        - 操作: UTMからGoogleマップへの変換を送信する。
        - 期待値: 指定と座標値の不一致を表示し、地図リンクを作らない。
        """
        expected = GeographicCoordinate(longitude=137.64905, latitude=34.74424)
        utm = to_utm(expected, zone_for_coordinate(expected))

        response = self.client.post(
            self.url,
            {
                "action": "utm_to_map",
                "grid_zone_designator": "53T",
                "easting": utm.easting,
                "northing": utm.northing,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["utm_to_map_form"].non_field_errors())
        self.assertNotIn("utm_to_map_result", response.context)

    def test_invalid_grid_zone_keeps_the_utm_tab_and_shows_field_error(self):
        """
        シナリオ:
        - 入力: UTMグリッドゾーン指定の上限を超えた番号と範囲内の座標値。
        - 操作: UTMからGoogleマップへの変換を送信する。
        - 期待値: 変換せず、グリッドゾーン指定の入力エラーをUTMタブ上に表示する。
        """
        response = self.client.post(
            self.url,
            {
                "action": "utm_to_map",
                "grid_zone_designator": "61S",
                "easting": 500000,
                "northing": 3800000,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            response.context["utm_to_map_form"].has_error("grid_zone_designator")
        )
        self.assertNotIn("utm_to_map_result", response.context)
        self.assertEqual(response.context["active_tab"], "utm")
