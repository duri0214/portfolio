import pytest
from playwright.sync_api import expect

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
    other_company = RentalCompany.objects.create(name="別会社", address="E2E")
    BillingPerson.objects.create(
        company=other_company, name="別担当", email="other@example.test"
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


def check_invoice_contacts(page, context, live_server):
    page.goto(live_server.url + "/rental_shop/invoice/create/")
    company = page.locator("#id_company")
    contacts = page.locator("#id_billing_person")
    company.select_option(label="E2E")
    expect(contacts.locator("option")).to_have_text(["---------", "E2E"])
    company.select_option(label="別会社")
    expect(contacts.locator("option")).to_have_text(["---------", "別担当"])
    company.select_option("")
    expect(contacts.locator("option")).to_have_text(["---------"])


@pytest.mark.django_db(transaction=True)
def test_rental_shop_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開き、請求先の会社を切り替える。
    - 期待値: 画面が表示され、選んだ会社の担当者だけが選択肢に表示される。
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
    ]
    exercise(
        live_server,
        data,
        "rental_shop",
        cases,
        extra_check=check_invoice_contacts,
        django_routes=("ren:ajax_load_billing_persons",),
    )
