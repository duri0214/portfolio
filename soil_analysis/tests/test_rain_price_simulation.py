from types import SimpleNamespace

from django.test import SimpleTestCase
from django.template.loader import render_to_string

from soil_analysis.domain.service.rain_price_simulation import (
    is_uniquely_favorable,
    simulate,
)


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

    def test_unique_advantage_requires_another_supplier_and_no_tie(self):
        first = {"area": SimpleNamespace(japan_map_code=9), "result": {"rate": 15}}
        second = {"area": SimpleNamespace(japan_map_code=7), "result": {"rate": 12}}
        tied = {"area": SimpleNamespace(japan_map_code=7), "result": {"rate": 15}}
        self.assertTrue(is_uniquely_favorable([first, second], 9))
        self.assertFalse(is_uniquely_favorable([first, second], 7))
        self.assertFalse(is_uniquely_favorable([first, tied], 9))
        self.assertFalse(is_uniquely_favorable([first], 9))
        self.assertFalse(is_uniquely_favorable([], 9))

    def test_supplier_results_show_top_ten_and_allow_remaining_to_expand(self):
        suppliers = [
            {
                "area": {"japan_map_code": number, "prefecture_name": f"候補{number}"},
                "result": {"distance": number, "price": 110, "rate": 10},
            }
            for number in range(1, 13)
        ]
        for count in (0, 10, 11, 12):
            with self.subTest(count=count):
                html = render_to_string(
                    "soil_analysis/prefecture/_supplier_results.html",
                    {
                        "crop": {"suppliers": suppliers[:count]},
                        "area": {"japan_map_code": 1},
                        "simulation_price": 100,
                    },
                )
                visible, _, remaining = html.partition("<details>")
                self.assertEqual(visible.count("<tr"), max(1, min(count, 10)) + 1)
                if count > 10:
                    self.assertIn(f"すべて見る（残り{count - 10}県）", remaining)
                    self.assertIn("候補11", remaining)
                    self.assertNotIn("候補11", visible)
                else:
                    self.assertEqual(remaining, "")
