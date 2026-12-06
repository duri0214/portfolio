from django.test import TestCase

from gmarker.domain.repository.google import NearbyPlaceRepository
from gmarker.models import NearbyPlace, Place, PlaceReview
from lib.geo.valueobject.coord import GoogleMapsCoord


class DefaultLocationTests(TestCase):
    def test_preserves_original_place_when_default_is_shared(self):
        """シナリオ:
        - 入力: 中心地点と検索結果が同じ実在地点を参照する状態。
        - 処理: 中心座標を変更する。
        - 期待値: 中心地点だけが新しい座標になり、元の地点と検索結果は変わらない。
        """
        place = Place.objects.create(
            place_id="external-place", name="既存地点", location="35,139"
        )
        default = NearbyPlace.objects.create(category=9, place=place)
        other = NearbyPlace.objects.create(category=2, place=place)

        updated = NearbyPlaceRepository.upsert_default_location(
            GoogleMapsCoord(36.3, 140.4)
        )

        self.assertEqual(updated.pk, default.pk)
        self.assertNotEqual(updated.place_id, place.pk)
        self.assertEqual(updated.place.location, "36.3,140.4")
        place.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(place.location, "35,139")
        self.assertEqual(other.place_id, place.pk)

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

    def test_detaches_shared_generated_location(self):
        """シナリオ:
        - 入力: 生成済みの中心地点を別のカテゴリも参照する状態。
        - 処理: 中心座標を更新する。
        - 期待値: 中心地点の参照先だけを変更し、共有元の座標を維持する。
        """
        default = NearbyPlaceRepository.upsert_default_location(
            GoogleMapsCoord(35.1, 139.2)
        )
        original = default.place
        other = NearbyPlace.objects.create(category=2, place=original)
        updated = NearbyPlaceRepository.upsert_default_location(
            GoogleMapsCoord(36.3, 140.4)
        )
        original.refresh_from_db()
        other.refresh_from_db()
        self.assertNotEqual(updated.place_id, original.pk)
        self.assertEqual(updated.place.location, "36.3,140.4")
        self.assertEqual(other.place.location, "35.1,139.2")

    def test_detaches_generated_location_with_reviews(self):
        """シナリオ:
        - 入力: 生成済み中心地点にレビューがある状態。
        - 処理: 中心座標を更新する。
        - 期待値: レビュー元の地点を変更せず、中心地点を別にする。
        """
        default = NearbyPlaceRepository.upsert_default_location(
            GoogleMapsCoord(35.1, 139.2)
        )
        original = default.place
        PlaceReview.objects.create(place=original, author="E2E")
        updated = NearbyPlaceRepository.upsert_default_location(
            GoogleMapsCoord(36.3, 140.4)
        )
        original.refresh_from_db()
        self.assertNotEqual(updated.place_id, original.pk)
        self.assertEqual(original.location, "35.1,139.2")
