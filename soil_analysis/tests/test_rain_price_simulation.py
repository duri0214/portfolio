from types import SimpleNamespace

from django.test import SimpleTestCase

from soil_analysis.domain.service.rain_price_simulation import simulate


class RainPriceSimulationTests(SimpleTestCase):
    def test_nearer_origin_has_higher_price(self):
        target = SimpleNamespace(japan_map_code=9, crop_names=["トマト"])
        near = SimpleNamespace(japan_map_code=7, crop_names=["トマト"])
        far = SimpleNamespace(japan_map_code=43, crop_names=["トマト"])
        near_result = simulate(near, target, 1000)
        far_result = simulate(far, target, 1000)
        self.assertLess(near_result["distance"], far_result["distance"])
        self.assertGreater(near_result["price"], far_result["price"])
        self.assertEqual(near_result["crops"], ["トマト"])

    def test_target_crop_registration_is_not_required(self):
        origin = SimpleNamespace(japan_map_code=9, crop_names=["米"])
        target = SimpleNamespace(japan_map_code=43, crop_names=["トマト"])
        self.assertIsNotNone(simulate(origin, target, 1000))
        self.assertIsNone(simulate(origin, origin, 1000))
