import json
import unittest
from pathlib import Path
from unittest.mock import patch

from chinatravel.evaluation.commonsense_constraint import evaluate_commonsense_constraints
from chinatravel.symbol_verification import commonsense_constraint as checks


class VenueAndTransportCosts(unittest.TestCase):
    def setUp(self):
        checks._set_tool_lang("zh")
        root = Path(__file__).resolve().parents[1]
        path = root / "chinatravel/agent/nesy_agent/plan_for_check/day3.json"
        self.plan = json.loads(path.read_text(encoding="utf-8"))
        self.legs = self.plan["itinerary"][0]["activities"][1]["transports"]

    def test_fractional_ticket(self):
        venues = checks.attractions.data["北京"]
        row = venues[venues.price % 1 != 0].iloc[0]
        activity = dict(type="attraction", position=row["name"], tickets=1,
                        start_time=row.opentime, end_time=row.endtime)
        plan = {"itinerary": [{"activities": [activity]}]}
        for price, expected in [(row.price, 0), (int(row.price), 1)]:
            activity.update(price=price, cost=price)
            result, _ = checks.Is_attractions_correct({"target_city": "北京"}, plan)
            self.assertEqual(result.iloc[0]["Incorrect price Information of attraction"], expected)

    def test_metro_cost_has_one_fixed_column(self):
        self.legs[1]["cost"] += 1
        plans = {"test": self.plan}
        macro, micro, table, passed = evaluate_commonsense_constraints(["test"], plans, plans)
        self.assertEqual(macro, 0)
        self.assertEqual(passed, [])
        self.assertEqual(len(table.columns) - 1, 27)
        self.assertEqual(table.iloc[0]["Incorrect cost information of Inner-City Transport"], 1)
        self.assertAlmostEqual(micro, 100 * 26 / 27)

    def test_incomplete_route(self):
        for route in (None, [], "unavailable", [{}]):
            with patch.object(checks.innercity_transport, "goto", return_value=route):
                result, _ = checks.Is_transport_correct(self.plan, self.plan)
                self.assertEqual(result.iloc[0].tolist(), [1, 1, 1])

    def test_missing_start(self):
        del self.legs[0]["start"]
        result, _ = checks.Is_transport_correct(self.plan, self.plan)
        self.assertEqual(result.iloc[0].tolist(), [1, 1, 1])

    def test_english_lookup_and_language_switch(self):
        from chinatravel.environment.tools.poi.apis import Poi

        poi = Poi(lang="en")
        self.assertEqual(poi.search("北京", "Hall of Supreme Harmony"),
                         poi.search("Beijing", "Hall of Supreme Harmony"))
        self.assertIsInstance(poi.search("Unknown", "Unknown"), str)
        path = Path(__file__).resolve().parents[1] / "chinatravel/agent/nesy_agent/plan_for_check_en/day2.json"
        plans = {"en": json.loads(path.read_text(encoding="utf-8"))}
        macro, micro, _ = checks.evaluate_commonsense_constraints(["en"], plans, plans)
        self.assertEqual((macro, micro), (100, 100))
