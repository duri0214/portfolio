"""仮定した雨と県庁所在地間の直線距離による価格試算。"""

from math import asin, cos, radians, sin, sqrt

# 都道府県コード順の県庁所在地の概略座標。
COORDINATES = (
    (43.06, 141.35),
    (40.82, 140.74),
    (39.70, 141.15),
    (38.27, 140.87),
    (39.72, 140.10),
    (38.24, 140.36),
    (37.75, 140.47),
    (36.34, 140.45),
    (36.57, 139.88),
    (36.39, 139.06),
    (35.86, 139.65),
    (35.60, 140.12),
    (35.69, 139.69),
    (35.45, 139.64),
    (37.90, 139.02),
    (36.70, 137.21),
    (36.59, 136.63),
    (36.07, 136.22),
    (35.66, 138.57),
    (36.65, 138.18),
    (35.39, 136.72),
    (34.98, 138.38),
    (35.18, 136.91),
    (34.73, 136.51),
    (35.00, 135.87),
    (35.02, 135.76),
    (34.69, 135.52),
    (34.69, 135.18),
    (34.69, 135.83),
    (34.23, 135.17),
    (35.50, 134.24),
    (35.47, 133.05),
    (34.66, 133.93),
    (34.40, 132.46),
    (34.19, 131.47),
    (34.07, 134.56),
    (34.34, 134.04),
    (33.84, 132.77),
    (33.56, 133.53),
    (33.61, 130.42),
    (33.25, 130.30),
    (32.75, 129.87),
    (32.79, 130.74),
    (33.24, 131.61),
    (31.91, 131.42),
    (31.56, 130.56),
    (26.21, 127.68),
)


def simulate(origin, target, price):
    """売り込み元の登録作物と距離に基づいて仮の価格を計算する。"""
    if not origin.crop_names or origin.japan_map_code == target.japan_map_code:
        return None
    lat1, lon1 = map(radians, COORDINATES[origin.japan_map_code - 1])
    lat2, lon2 = map(radians, COORDINATES[target.japan_map_code - 1])
    a = (
        sin((lat2 - lat1) / 2) ** 2
        + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    )
    distance = 12742 * asin(sqrt(min(1, a)))
    rate = 0.2 / (1 + distance / 500)
    return {
        "crops": origin.crop_names,
        "distance": round(distance),
        "rate": rate * 100,
        "price": price * (1 + rate),
        "increase": price * rate,
    }


def is_uniquely_favorable(suppliers, origin_code):
    """距離順の候補に競合があり、自県だけが最も近いかを返す。"""
    return (
        len(suppliers) > 1
        and suppliers[0]["area"].japan_map_code == origin_code
        and suppliers[0]["result"]["rate"] > suppliers[1]["result"]["rate"]
    )
