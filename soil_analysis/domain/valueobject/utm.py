from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class GeographicCoordinate:
    """UTMに変換できるWGS84緯度経度。

    Attributes:
        longitude (float): 経度（度）。
        latitude (float): 緯度（度）。
    """

    longitude: float
    latitude: float

    def __post_init__(self):
        if not (
            isfinite(self.longitude)
            and isfinite(self.latitude)
            and -180 <= self.longitude <= 180
            and -80 <= self.latitude <= 84
        ):
            raise ValueError(
                "coordinate is outside the UTM latitude or longitude range"
            )


@dataclass(frozen=True)
class UtmZone:
    """WGS84 UTM投影のゾーンと半球。

    Attributes:
        number (int): ゾーン番号（1〜60）。
        northern (bool): 北半球の場合はTrue、南半球の場合はFalse。
    """

    number: int
    northern: bool

    def __post_init__(self):
        if type(self.number) is not int or not 1 <= self.number <= 60:
            raise ValueError("UTM zone must be an integer between 1 and 60")
        if type(self.northern) is not bool:
            raise ValueError("northern must be a boolean")


@dataclass(frozen=True)
class UtmGridZoneDesignator:
    """UTMのゾーン番号と緯度帯を表すグリッドゾーン指定。

    Attributes:
        number (int): ゾーン番号（1〜60）。
        band (str): 緯度帯の文字（C〜X、IとOを除く）。
    """

    number: int
    band: str

    BANDS = "CDEFGHJKLMNPQRSTUVWX"

    def __post_init__(self):
        if type(self.number) is not int or not 1 <= self.number <= 60:
            raise ValueError("UTM zone must be an integer between 1 and 60")
        if not isinstance(self.band, str) or self.band not in self.BANDS:
            raise ValueError("UTM latitude band must be a valid letter from C to X")

    @classmethod
    def from_string(cls, value: str) -> UtmGridZoneDesignator:
        """機器表示のグリッドゾーン指定（例: 53S）を値にする。"""
        if not isinstance(value, str):
            raise ValueError("UTM grid zone designator must be text")
        normalized = "".join(value.upper().split())
        if len(normalized) < 2 or len(normalized) > 3:
            raise ValueError("UTM grid zone designator must look like 53S")
        number_text, band = normalized[:-1], normalized[-1]
        if not number_text.isdecimal():
            raise ValueError("UTM grid zone designator must start with a zone number")
        return cls(int(number_text), band)

    @classmethod
    def from_coordinate(
        cls, coordinate: GeographicCoordinate, zone: UtmZone
    ) -> UtmGridZoneDesignator:
        """緯度から緯度帯を求め、指定ゾーンと組み合わせる。"""
        if not isinstance(coordinate, GeographicCoordinate) or not isinstance(
            zone, UtmZone
        ):
            raise ValueError("coordinate and zone must be valid UTM values")
        if zone.northern != (coordinate.latitude >= 0):
            raise ValueError("latitude does not match the UTM hemisphere")
        band_index = min(int((coordinate.latitude + 80) // 8), len(cls.BANDS) - 1)
        return cls(zone.number, cls.BANDS[band_index])

    @property
    def zone(self) -> UtmZone:
        """緯度帯から半球を得て、変換サービスが使うゾーンを返す。"""
        return UtmZone(self.number, self.band >= "N")

    def __str__(self) -> str:
        return f"{self.number}{self.band}"


@dataclass(frozen=True)
class UtmCoordinate:
    """WGS84 UTM座標と、その解釈に必要なゾーン・半球。

    Attributes:
        easting (float): 東距（メートル）。
        northing (float): 北距（メートル）。
        zone (UtmZone): ゾーンと半球。
    """

    easting: float
    northing: float
    zone: UtmZone

    def __post_init__(self):
        if not isinstance(self.zone, UtmZone):
            raise ValueError("zone must be a UtmZone")
        if not (
            isfinite(self.easting)
            and isfinite(self.northing)
            and 100000 <= self.easting <= 900000
            and 0 <= self.northing <= 10000000
        ):
            raise ValueError("coordinate is outside the supported UTM range")
