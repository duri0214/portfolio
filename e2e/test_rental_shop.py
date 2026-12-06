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
    WarehouseStaff,
)
from support import exercise


def prepare_app(data, monkeypatch):
    user = data["user"]
    staff = UserAttribute.objects.create(user=user, nickname="E2E")
    warehouse = Warehouse.objects.create(
        code="E2E", name="E2E", width=1, height=1, depth=1
    )
    status = RentalStatus.objects.create(pk=RentalStatus.STOCK, name="在庫")
    RentalStatus.objects.create(pk=RentalStatus.RENTAL, name="貸出中")
    RentalStatus.objects.create(pk=RentalStatus.CART, name="カート内")
    WarehouseStaff.objects.create(warehouse=warehouse, staff=staff)
    item = Item.objects.create(
        serial_number="E2E",
        name="E2E",
        price=100,
        pos_x=1,
        pos_y=1,
        pos_z=1,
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
    billing_status = BillingStatus.objects.create(pk=1, name="E2E")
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
    company.select_option(label="別会社")
    expect(contacts.locator("option")).to_have_text(["---------", "別担当"])
    contacts.select_option(label="別担当")
    page.locator("#id_rental_start_date").fill("2025-02-01")
    page.locator("#id_rental_end_date").fill("2025-02-08")
    page.get_by_role("button", name="送信").click()
    expect(page.get_by_role("heading", name="請求書の詳細")).to_be_visible()
    expect(page.get_by_role("row").filter(has_text="会社名")).to_contain_text("別会社")
    expect(page.get_by_role("row").filter(has_text="請求側担当者")).to_contain_text(
        "別担当"
    )


def check_rental_checkout(page, context, live_server, data):
    page.goto(live_server.url + f"/rental_shop/?warehouse_id={data['warehouse'].pk}")
    page.locator(f"form[action='/rental_shop/rent/{data['item'].pk}/'] button").click()
    invoice_link = page.locator("a[href='/rental_shop/invoice/create/']").last
    expect(invoice_link).to_be_visible()
    invoice_link.click()
    page.locator("#id_company").select_option(label="E2E")
    contacts = page.locator("#id_billing_person")
    expect(contacts.locator("option")).to_have_text(["---------", "E2E"])
    contacts.select_option(label="E2E")
    page.locator("#id_rental_start_date").fill("2025-02-01")
    page.locator("#id_rental_end_date").fill("2025-02-08")
    page.get_by_role("button", name="送信").click()
    expect(page.get_by_role("heading", name="請求書の詳細")).to_be_visible()
    expect(page.get_by_role("link", name="E2E").last).to_be_visible()
    item_row = page.get_by_role("row").filter(has_text="E2E").last
    expect(item_row).to_contain_text("100円")
    item_row.get_by_role("link", name="E2E").click()
    expect(page.get_by_text("貸出中", exact=True)).to_be_visible()


def check_rental_workflows(page, context, live_server, data):
    check_invoice_contacts(page, context, live_server)
    check_rental_checkout(page, context, live_server, data)


@pytest.mark.django_db(transaction=True)
def test_rental_shop_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 請求先を切り替え、請求書登録と倉庫品の貸出確定を画面操作する。
    - 期待値: 担当者の選択肢が連動し、商品がカートから請求書に紐づく。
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
        extra_check=lambda page, context, server: check_rental_workflows(
            page, context, server, data
        ),
        django_routes=("ren:ajax_load_billing_persons",),
    )
