from django.test import TestCase
from django.urls import reverse

from taxonomy.models import (
    Breed,
    Classification,
    Family,
    Genus,
    Kingdom,
    Phylum,
    Species,
    Tag,
)


class TaxonomyCreateViewsTest(TestCase):
    def test_create_and_validate_each_level(self):
        """各登録画面の表示、必須項目エラー、正常登録を確認する。"""
        kingdom = Kingdom.objects.create(name="界", name_en="Kingdom")
        phylum = Phylum.objects.create(name="門", name_en="Phylum", kingdom=kingdom)
        classification = Classification.objects.create(
            name="綱", name_en="Class", phylum=phylum
        )
        family = Family.objects.create(
            name="科", name_en="Family", classification=classification
        )
        genus = Genus.objects.create(name="属", name_en="Genus", family=family)
        species = Species.objects.create(name="種", name_en="Species", genus=genus)
        cases = [
            (
                "kingdom",
                Kingdom,
                {"name": "新界", "name_en": "New kingdom", "remark": "備考"},
            ),
            (
                "phylum",
                Phylum,
                {
                    "name": "新門",
                    "name_en": "New phylum",
                    "remark": "備考",
                    "kingdom": kingdom.pk,
                },
            ),
            (
                "classification",
                Classification,
                {
                    "name": "新綱",
                    "name_en": "New class",
                    "remark": "備考",
                    "phylum": phylum.pk,
                },
            ),
            (
                "family",
                Family,
                {
                    "name": "新科",
                    "name_en": "New family",
                    "remark": "備考",
                    "classification": classification.pk,
                },
            ),
            (
                "genus",
                Genus,
                {
                    "name": "新属",
                    "name_en": "New genus",
                    "remark": "備考",
                    "family": family.pk,
                },
            ),
            (
                "species",
                Species,
                {
                    "name": "新種",
                    "name_en": "New species",
                    "remark": "備考",
                    "genus": genus.pk,
                },
            ),
            (
                "breed",
                Breed,
                {"name": "新品種", "name_kana": "シンヒンシュ", "species": species.pk},
            ),
            ("tag", Tag, {"name": "新タグ", "remark": "備考"}),
        ]
        for name, model, data in cases:
            with self.subTest(name=name):
                data.pop("remark", None)
                url = reverse(f"txo:{name}_create")
                self.assertEqual(self.client.get(url).status_code, 200)
                invalid = self.client.post(url, {})
                self.assertEqual(invalid.status_code, 200)
                self.assertTrue(invalid.context["form"].errors)
                response = self.client.post(url, data)
                self.assertRedirects(
                    response, reverse("txo:index"), fetch_redirect_response=False
                )
                self.assertTrue(model.objects.filter(name=data["name"]).exists())
