from django.test import TestCase

from gmarker.domain.repository.google import NearbyPlaceRepository
from gmarker.models import NearbyPlace
from lib.geo.valueobject.coord import GoogleMapsCoord


class DefaultLocationTests(TestCase):
    def test_creates_then_updates_default_location(self):
        """シナリオ:
        - 入力: 中心地点がない状態と二つの座標。
        - 処理: 一つ目を登録し、二つ目で更新する。
        - 期待値: 中心地点は一件で、関連する場所に最新座標が保存される。
        """
        first = NearbyPlaceRepository.upsert_default_location(
            GoogleMapsCoord(35.1, 139.2)
        )
        second = NearbyPlaceRepository.upsert_default_location(
            GoogleMapsCoord(36.3, 140.4)
        )
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(NearbyPlace.objects.filter(category=9).count(), 1)
        second.refresh_from_db()
        self.assertEqual(second.place.location, "36.3,140.4")
