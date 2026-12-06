from dataclasses import FrozenInstanceError
from unittest import TestCase

from soil_analysis.domain.service.utm import from_utm, to_utm, zone_for_coordinate
from soil_analysis.domain.valueobject.utm import (
    GeographicCoordinate,
    UtmCoordinate,
    UtmGridZoneDesignator,
    UtmZone,
)


class UtmTest(TestCase):
    def test_grid_zone_designator_maps_latitude_band_to_hemisphere(self):
        """
        シナリオ:
        - 入力: Garmin形式の53Sと、北半球・南半球の座標。
        - 操作: グリッドゾーン指定を解析・生成する。
        - 期待値: 53Sは北半球の53ゾーンとなり、座標の緯度帯を表示する。
        """
        designator = UtmGridZoneDesignator.from_string("53s")
        northern_coordinate = GeographicCoordinate(137.64905, 34.74424)
        southern_coordinate = GeographicCoordinate(151.2093, -33.8688)

        self.assertEqual(designator.zone, UtmZone(53, True))
        self.assertEqual(
            str(
                UtmGridZoneDesignator.from_coordinate(
                    northern_coordinate, designator.zone
                )
            ),
            "53S",
        )
        self.assertEqual(
            str(
                UtmGridZoneDesignator.from_coordinate(
                    southern_coordinate, zone_for_coordinate(southern_coordinate)
                )
            ),
            "56H",
        )

    def test_invalid_grid_zone_designators_are_rejected(self):
        """
        シナリオ:
        - 入力: 範囲外のゾーン番号、無効な緯度帯、形式不正の指定。
        - 操作: グリッドゾーン指定を解析する。
        - 期待値: すべてValueErrorとなり、変換へ進まない。
        """
        for value in ("0S", "61S", "53I", "53O", "S", "053S"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                UtmGridZoneDesignator.from_string(value)

    def test_zone_for_coordinate_uses_longitude_and_hemisphere(self):
        """
        シナリオ:
        - 入力: 日本、南半球、ゾーン境界、ノルウェー、スヴァールバルの座標。
        - 操作: 標準のUTMゾーンを選ぶ。
        - 期待値: ゾーン番号と半球が各地域のUTM規則に合う。
        """
        cases = [
            (137.64905, 34.74424, 53, True),
            (-45, 10, 23, True),
            (174, -44, 60, False),
            (180, 0, 60, True),
            (6, 60, 32, True),
            (15, 75, 33, True),
        ]

        for longitude, latitude, number, northern in cases:
            with self.subTest(longitude=longitude, latitude=latitude):
                coordinate = GeographicCoordinate(longitude, latitude)

                zone = zone_for_coordinate(coordinate)

                self.assertEqual(zone, UtmZone(number, northern))

    def test_proj_published_examples(self):
        """シナリオ: 入力: PROJの北半球・南半球の例。処理: 双方向変換。期待値: 公開値と一致しゾーンを保持。"""
        for lon, lat, number, north, east, northing in [
            (12, 56, 32, True, 687071.44, 6210141.33),
            (174, -44, 59, False, 740526.32, 5123750.87),
        ]:
            with self.subTest(zone=number):
                zone = UtmZone(number, north)
                utm = to_utm(GeographicCoordinate(lon, lat), zone)
                self.assertEqual(utm.zone, zone)
                self.assertAlmostEqual(utm.easting, east, delta=0.01)
                self.assertAlmostEqual(utm.northing, northing, delta=0.01)
                result = from_utm(UtmCoordinate(east, northing, zone))
                self.assertAlmostEqual(result.longitude, lon, delta=0.000001)
                self.assertAlmostEqual(result.latitude, lat, delta=0.000001)

    def test_invalid_values_and_hemisphere(self):
        """シナリオ: 入力: 無効な値と異なる半球。処理: 値の作成・変換。期待値: ValueError。"""
        for number, north in [(0, True), (61, True), (True, True), (31, 1)]:
            with (
                self.subTest(number=number, north=north),
                self.assertRaises(ValueError),
            ):
                UtmZone(number, north)
        for lon, lat in [(0, 85), (float("nan"), 0), (181, 0)]:
            with self.subTest(lon=lon, lat=lat), self.assertRaises(ValueError):
                GeographicCoordinate(lon, lat)
        with self.assertRaises(ValueError):
            UtmCoordinate(0, 0, UtmZone(31, True))
        with self.assertRaises(ValueError):
            to_utm(GeographicCoordinate(0, -1), UtmZone(31, True))

    def test_value_objects_are_immutable(self):
        """シナリオ: 入力: 座標とゾーンの値。処理: 属性を変更。期待値: 更新を拒否する。"""
        zone = UtmZone(32, True)
        coordinate = UtmCoordinate(500000, 0, zone)
        with self.assertRaises(FrozenInstanceError):
            zone.number = 33
        with self.assertRaises(FrozenInstanceError):
            coordinate.easting = 600000
