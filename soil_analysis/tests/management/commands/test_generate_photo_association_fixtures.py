from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from soil_analysis.models import (
    Company,
    CompanyCategory,
    CultivationType,
    JmaArea,
    JmaCity,
    JmaPrefecture,
    JmaRegion,
    Land,
    UserAttribute,
)


class PhotoAssociationFixtureCommandTest(TestCase):
    def test_command_creates_four_susumu_lands_idempotently(self):
        """
        シナリオ:
        - 入力: サンプル法人、圃場オーナー、作型、浜松市のJMA市区町村。
        - 処理: 写真紐づけ用のサンプル圃場生成コマンドを2回実行する。
        - 期待値: KMLのA1〜A4に対応する圃場が4件だけ作成され、重複しない。
        """
        owner = get_user_model().objects.create_user(username="photo-owner")
        category = CompanyCategory.objects.create(name="農業法人")
        company = Company.objects.create(
            id=1, name="写真紐づけサンプル法人", category=category
        )
        UserAttribute.objects.create(
            user=owner,
            role=UserAttribute.Role.OWNER,
            organization=company.name,
        )
        CultivationType.objects.create(id=1, name="露地")
        area = JmaArea.objects.create(code="220000", name="静岡県エリア")
        prefecture = JmaPrefecture.objects.create(
            code="220000", name="静岡県", jma_area=area
        )
        region = JmaRegion.objects.create(
            code="220010", name="静岡県地域", jma_prefecture=prefecture
        )
        city = JmaCity.objects.create(
            code="2201100", name="浜松市中央区", jma_region=region
        )

        call_command("generate_photo_association_fixtures", verbosity=0)
        call_command("generate_photo_association_fixtures", verbosity=0)

        lands = Land.objects.filter(company=company).order_by("name")
        self.assertEqual(lands.count(), 4)
        self.assertEqual(
            set(lands.values_list("name", "center")),
            {
                ("【サンプル】静岡ススムA1", "34.7441225,137.6487867"),
                ("【サンプル】静岡ススムA2", "34.7438825,137.648955"),
                ("【サンプル】静岡ススムA3", "34.7436191,137.6491226"),
                ("【サンプル】静岡ススムA4", "34.7432844,137.6493423"),
            },
        )
        self.assertEqual(set(lands.values_list("jma_city_id", flat=True)), {city.pk})
