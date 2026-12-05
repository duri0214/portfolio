from django.test import SimpleTestCase


class RemovedBreedTagUpdateUrlTests(SimpleTestCase):
    def test_removed_url_returns_not_found(self):
        for method in (self.client.get, self.client.post):
            with self.subTest(method=method.__name__):
                self.assertEqual(method("/taxonomy/breed_tag/update/").status_code, 404)
