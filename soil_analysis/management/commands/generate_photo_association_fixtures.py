from django.core.management.base import BaseCommand, CommandError

from soil_analysis.models import Company, CultivationType, JmaCity, Land, UserAttribute

SUSUMU_SAMPLE_LANDS = (
    ("【サンプル】静岡ススムA1", "34.7441225,137.6487867"),
    ("【サンプル】静岡ススムA2", "34.7438825,137.648955"),
    ("【サンプル】静岡ススムA3", "34.7436191,137.6491226"),
    ("【サンプル】静岡ススムA4", "34.7432844,137.6493423"),
)


class Command(BaseCommand):
    help = "写真と圃場の紐づけ画面用に、静岡ススムA1〜A4の圃場サンプルを作成します。"

    def handle(self, *args, **options):
        company = Company.objects.filter(pk=1).first()
        cultivation_type = CultivationType.objects.filter(pk=1).first()
        owner_attribute = (
            UserAttribute.objects.select_related("user")
            .filter(
                role=UserAttribute.Role.OWNER,
                organization=company.name if company else None,
            )
            .order_by("id")
            .first()
        )
        cities = JmaCity.objects.filter(
            name__startswith="浜松市",
            jma_region__jma_prefecture__name="静岡県",
        ).order_by("name", "id")
        city = cities.filter(name__contains="中央区").first() or cities.first()

        if company is None:
            raise CommandError("サンプル圃場用のCompany(pk=1)が見つかりません。")
        if cultivation_type is None:
            raise CommandError(
                "サンプル圃場用のCultivationType(pk=1)が見つかりません。"
            )
        if owner_attribute is None:
            raise CommandError("サンプル法人の圃場オーナーが見つかりません。")
        if city is None:
            raise CommandError("静岡県の浜松市JMA市区町村マスタが見つかりません。")

        for name, center in SUSUMU_SAMPLE_LANDS:
            Land.objects.update_or_create(
                name=name,
                company=company,
                defaults={
                    "jma_city": city,
                    "center": center,
                    "area": 11.0,
                    "cultivation_type": cultivation_type,
                    "owner": owner_attribute.user,
                    "remark": (
                        "sample=true; sample_type=photo_association; "
                        "source=静岡ススムA1-A4.kml"
                    ),
                },
            )

        self.stdout.write(
            self.style.SUCCESS("ススムA1〜A4のサンプル圃場を作成しました。")
        )
