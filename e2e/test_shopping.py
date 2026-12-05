from pathlib import Path
import base64

from django.conf import settings
import pytest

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
    product_image.write_bytes(
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Zl1sAAAAASUVORK5CYII="
        )
    )
    purchase = BuyingHistory.objects.create(
        product=product, user=user, price=100, quantity=1, stripe_id="e2e"
    )
    return {"product": product, "purchase": purchase, "shopping_staff": shopping_staff}


@pytest.mark.django_db(transaction=True)
def test_shopping_pages(live_server, e2e_data):
    """シナリオ:
    - 入力: 対象アプリの URL とテストデータ。
    - 処理: URL を開く。
    - 期待値: 画面と応答が期待どおりに返る。
    """
    data = e2e_data
    cases = [
        ("/shopping/", "page", 200, False),
        ("/shopping/store-planning/", "page", 200, False),
        ("/shopping/product/create/single/", "page", 200, False),
        ("/shopping/product/create/bulk/", "page", 200, False),
        ("/shopping/staff/create/", "page", 200, False),
        (f"/shopping/payment/confirm/{data['product'].pk}/", "page", 200, False),
        (f"/shopping/payment/complete/{data['purchase'].pk}/", "page", 200, False),
        (f"/shopping/product/detail/{data['product'].pk}/", "page", 200, False),
        (f"/shopping/product/edit/{data['product'].pk}/", "page", 200, False),
        (f"/shopping/staff/detail/{data['shopping_staff'].pk}/", "page", 200, False),
        (f"/shopping/staff/edit/{data['shopping_staff'].pk}/", "page", 200, False),
        ("/shopping/store-planning/stores/create/", "page", 200, True),
    ]
    exercise(live_server, data, "shopping", cases)
