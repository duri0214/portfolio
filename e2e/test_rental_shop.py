import pytest

from rental_shop.models import (
    UserAttribute,
    Warehouse,
    RentalStatus,
    Item,
    Company as RentalCompany,
    BillingPerson,
    BillingStatus,
    Invoice,
)
from support import exercise


def prepare_app(data, monkeypatch):
    user = data["user"]
    staff = UserAttribute.objects.create(user=user, nickname="E2E")
    warehouse = Warehouse.objects.create(
        code="E2E", name="E2E", width=1, height=1, depth=1
    )
    status = RentalStatus.objects.create(name="E2E")
    item = Item.objects.create(
        serial_number="E2E",
        name="E2E",
        price=100,
        pos_x=0,
        pos_y=0,
        pos_z=0,
        rental_status=status,
        staff=staff,
        warehouse=warehouse,
    )
    rental_company = RentalCompany.objects.create(name="E2E", address="E2E")
    billing_person = BillingPerson.objects.create(
        company=rental_company, name="E2E", email="e2e@example.test"
    )
    billing_status = BillingStatus.objects.create(name="E2E")
    invoice = Invoice.objects.create(
        company=rental_company,
        billing_person=billing_person,
        billing_status=billing_status,
        staff=staff,
    )
    return {
        "billing_status": billing_status,
        "invoice": invoice,
        "item": item,
        "rental_company": rental_company,
        "warehouse": warehouse,
    }


@pytest.mark.django_db(transaction=True)
def test_rental_shop_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/rental_shop/", "page", 200, False),
        ("/rental_shop/create/", "page", 200, False),
        ("/rental_shop/invoice/create/", "page", 200, False),
        ("/rental_shop/invoice/list/", "page", 200, False),
        (f"/rental_shop/rent/{data['item'].pk}/", "page", 200, False),
        (f"/rental_shop/reset/{data['warehouse'].pk}/", "page", 200, False),
        (f"/rental_shop/invoice/detail/{data['invoice'].pk}/", "page", 200, False),
        (f"/rental_shop/invoice/list/{data['billing_status'].pk}/", "page", 200, False),
        (f"/rental_shop/detail/{data['item'].pk}/", "page", 200, False),
        (
            f"/rental_shop/ajax/load-billing-persons/?company_id={data['rental_company'].pk}",
            "request",
            200,
            False,
        ),
    ]
    exercise(live_server, data, "rental_shop", cases)
