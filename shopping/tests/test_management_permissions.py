from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from shopping.models import Product


class ManagementPermissionsTests(TestCase):
    """管理者専用操作のアクセス制御を確認する。"""

    def test_management_views_require_superuser(self):
        """シナリオ:
        - 入力: 未ログイン、一般スタッフ、管理者と管理画面の URL。
        - 処理: 商品登録・編集と店員登録へ GET と POST で直接アクセスする。
        - 期待値: 管理者のみアクセスでき、その他は 403 で商品が変わらない。
        """
        user_model = get_user_model()
        staff = user_model.objects.create_user("staff", is_staff=True)
        admin = user_model.objects.create_superuser(
            "admin", "admin@example.test", "password"
        )
        product = Product.objects.create(code="original", name="original", price=100)
        urls = [
            reverse("shp:product_create_single"),
            reverse("shp:product_create_bulk"),
            reverse("shp:staff_create"),
            reverse("shp:product_edit", kwargs={"pk": product.pk}),
        ]
        for user, expected in ((None, 403), (staff, 403), (admin, 200)):
            if user is None:
                self.client.logout()
            else:
                self.client.force_login(user)
            for url in urls:
                for method in (self.client.get, self.client.post):
                    with self.subTest(user=user, url=url, method=method.__name__):
                        self.assertEqual(method(url).status_code, expected)
        product.refresh_from_db()
        self.assertEqual(product.name, "original")
        self.assertEqual(Product.objects.count(), 1)
