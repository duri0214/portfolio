from pathlib import Path
from types import SimpleNamespace

from django.conf import settings
from PIL import Image
import pytest
from playwright.sync_api import expect

from shopping.models import (
    Product,
    BuyingHistory,
    UserAttribute as ShoppingUserAttribute,
)
from support import exercise


def prepare_app(data, monkeypatch):
    user = data["user"]
    shopping_staff = ShoppingUserAttribute.objects.create(
        user=user, role="staff", nickname="E2E"
    )
    product = Product.objects.create(
        code="E2E", name="E2E", price=100, description="E2E", picture="shopping/e2e.png"
    )
    product_image = Path(settings.MEDIA_ROOT) / "shopping" / "e2e.png"
    product_image.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (1, 1), "white").save(product_image, format="PNG")
    purchase = BuyingHistory.objects.create(
        product=product, user=user, price=100, quantity=1, stripe_id="e2e"
    )
    monkeypatch.setattr(
        "shopping.views.StripePaymentService.create_payment",
        lambda self, intent: SimpleNamespace(
            success=True, client_secret="e2e-secret", payment_id="e2e-payment"
        ),
    )
    monkeypatch.setattr(
        "shopping.views.StripePaymentService.confirm_payment",
        lambda self, payment_id: SimpleNamespace(success=True, error_message=None),
    )
    return {"product": product, "purchase": purchase, "shopping_staff": shopping_staff}


def check_store_permissions(page, context, live_server, data):
    path = live_server.url + "/shopping/store-planning/"
    context.clear_cookies()
    page.goto(path)
    expect(page.get_by_role("button", name="店舗登録")).to_be_disabled()
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.reload()
    expect(page.get_by_role("button", name="店舗登録")).to_be_disabled()
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["admin_session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.reload()
    page.get_by_role("link", name="店舗登録").click()
    assert "/shopping/store-planning/stores/create/" in page.url


def check_purchase_summary(page, context, live_server, data):
    page.route(
        "https://js.stripe.com/v3/",
        lambda route: route.fulfill(
            status=200,
            content_type="application/javascript",
            body=(
                "window.Stripe = function () { return {"
                "elements: function () { return {create: function () {"
                "return {mount: function () {}};}};},"
                "confirmPayment: async function () { return {}; }};};"
            ),
        ),
    )
    context.add_cookies(
        [
            {
                "name": "sessionid",
                "value": data["session"].session_key,
                "url": live_server.url,
            }
        ]
    )
    page.goto(f"{live_server.url}/shopping/product/detail/{data['product'].pk}/")
    page.get_by_label("数量").fill("2")
    page.get_by_role("button", name="購入手続きへ進む").click()
    expect(page.get_by_role("heading", name="決済確認")).to_be_visible()
    expect(page.get_by_text("100円 × 2 = 200円")).to_be_visible()
    expect(page.get_by_text("220円", exact=True)).to_be_visible()
    page.get_by_role("button", name="支払う").click()
    expect(
        page.get_by_role("heading", name="ご購入ありがとうございます！")
    ).to_be_visible()
    expect(page.get_by_text("購入が完了しました")).to_be_visible()


def check_product_registration(page, context, live_server, data):
    page.goto(live_server.url + "/shopping/")
    page.get_by_role("link", name="単品登録").click()
    page.locator("#id_code").fill("E2E-NEW")
    page.locator("#id_name").fill("画面テスト商品")
    page.locator("#id_price").fill("500")
    page.locator("#id_description").fill("テスト用商品")
    page.locator("#id_picture").set_input_files(data["product"].picture.path)
    page.get_by_role("button", name="登録", exact=True).click()
    expect(page.get_by_role("heading", name="画面テスト商品")).to_be_visible()
    expect(page.get_by_text("価格: ￥500")).to_be_visible()


def check_shopping(page, context, live_server, data):
    check_store_permissions(page, context, live_server, data)
    check_product_registration(page, context, live_server, data)
    check_purchase_summary(page, context, live_server, data)


@pytest.mark.django_db(transaction=True)
def test_shopping_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: 権限別導線、商品登録、商品購入から決済完了までを画面操作する。
    - 期待値: 管理者が商品登録に進め、固定した決済成功応答後に購入完了を表示する。
    """
    data = e2e_data
    cases = [
        ("/shopping/", "page", 200, False),
        ("/shopping/store-planning/", "page", 200, False),
        ("/shopping/product/create/single/", "page", 200, True),
        ("/shopping/product/create/bulk/", "page", 200, True),
        ("/shopping/staff/create/", "page", 200, True),
        (f"/shopping/payment/confirm/{data['product'].pk}/", "page", 200, False),
        (f"/shopping/payment/complete/{data['purchase'].pk}/", "page", 200, False),
        (f"/shopping/product/detail/{data['product'].pk}/", "page", 200, False),
        (f"/shopping/product/edit/{data['product'].pk}/", "page", 200, True),
        (f"/shopping/staff/detail/{data['shopping_staff'].pk}/", "page", 200, False),
        (f"/shopping/staff/edit/{data['shopping_staff'].pk}/", "page", 200, False),
        ("/shopping/store-planning/stores/create/", "page", 200, True),
    ]
    exercise(
        live_server,
        data,
        "shopping",
        cases,
        extra_check=lambda page, context, server: check_shopping(
            page, context, server, data
        ),
    )
