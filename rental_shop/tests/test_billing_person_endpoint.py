from django.test import TestCase
from django.urls import reverse

from rental_shop.models import BillingPerson, Company


class BillingPersonEndpointTests(TestCase):
    def test_returns_only_selected_company_contacts(self):
        """シナリオ:
        - 入力: 異なる会社の請求担当者。
        - 処理: 会社を指定して担当者一覧を GET する。
        - 期待値: 指定会社の担当者だけを JSON で返す。
        """
        company = Company.objects.create(name="対象", address="住所")
        other = Company.objects.create(name="別会社", address="住所")
        person = BillingPerson.objects.create(
            company=company, name="担当", email="a@example.test"
        )
        BillingPerson.objects.create(
            company=other, name="別担当", email="b@example.test"
        )
        response = self.client.get(
            reverse("ren:ajax_load_billing_persons"), {"company_id": company.pk}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [{"id": person.pk, "name": "担当"}])
