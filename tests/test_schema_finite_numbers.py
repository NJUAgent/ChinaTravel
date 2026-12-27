import copy
import json
from pathlib import Path
import unittest

from chinatravel.evaluation.schema_constraint import evaluate_schema_constraints

SCHEMA = json.loads(
    (Path(__file__).resolve().parents[1] / "chinatravel/evaluation/output_schema.json").read_text(encoding="utf-8")
)
PLAN = {
    "people_number": 1,
    "start_city": "上海",
    "target_city": "杭州",
    "itinerary": [{"day": 1, "activities": [{
        "type": "lunch", "position": "restaurant", "start_time": "12:00", "end_time": "13:00",
        "price": 20.5, "cost": 20.5,
        "transports": [{
            "start": "a", "end": "b", "mode": "walk", "start_time": "11:50", "end_time": "12:00",
            "price": 0, "cost": 0, "distance": 0.5,
        }],
    }]}],
}


class SchemaFiniteNumberTest(unittest.TestCase):
    def passes(self, plan):
        return evaluate_schema_constraints(["q"], {"q": plan}, SCHEMA)[2] == ["q"]

    def test_only_actual_numbers_pass(self):
        for value in (0, 20, 20.5):
            with self.subTest(value=value):
                plan = copy.deepcopy(PLAN)
                plan["itinerary"][0]["activities"][0]["cost"] = value
                self.assertTrue(self.passes(plan))

        invalid = [json.loads(text) for text in ("NaN", "Infinity", "-Infinity", "null", '""', "true")]
        for value in invalid:
            for field in ("price", "cost"):
                with self.subTest(value=value, field=field):
                    plan = copy.deepcopy(PLAN)
                    plan["itinerary"][0]["activities"][0][field] = value
                    self.assertFalse(self.passes(plan))
            for field in ("price", "cost", "distance"):
                with self.subTest(value=value, transport_field=field):
                    plan = copy.deepcopy(PLAN)
                    plan["itinerary"][0]["activities"][0]["transports"][0][field] = value
                    self.assertFalse(self.passes(plan))
