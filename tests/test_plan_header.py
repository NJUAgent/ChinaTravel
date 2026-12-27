import copy
import unittest

from chinatravel.agent.nesy_verifier.verifier.commonsense_constraint_nl import collect_header_error
from chinatravel.symbol_verification.commonsense_constraint import Is_activity_grounded

QUERY = {"start_city": "南京", "target_city": "上海", "people_number": 1}
PLAN = {
    "start_city": "南京", "target_city": "上海", "people_number": 1,
    "itinerary": [{"day": day, "activities": []} for day in (1, 2, 3)],
}


class PlanHeaderTest(unittest.TestCase):
    def passes(self, days=(1, 2, 3), query=QUERY, **header):
        plan = copy.deepcopy({**PLAN, **header})
        for item, day in zip(plan["itinerary"], days):
            item["day"] = day
        table, _ = Is_activity_grounded(query, plan)
        passed = table.iloc[0].sum() == 0
        self.assertEqual(collect_header_error(query, plan) == [], passed)
        return passed

    def test_days_are_numbered_from_one_in_order(self):
        self.assertTrue(self.passes())
        for days in ((1, 1, 1), (3, 2, 1), (0, 1, 2), (1, 2, 4), (None, 2, 3)):
            with self.subTest(days=days):
                self.assertFalse(self.passes(days))

    def test_cities_match_the_query(self):
        for key in ("start_city", "target_city"):
            for city in ("北京", "火星", None):
                with self.subTest(key=key, city=city):
                    self.assertFalse(self.passes(**{key: city}))

    def test_city_names_match_in_either_language(self):
        self.assertTrue(self.passes(start_city="Nanjing", target_city="Shanghai"))
        self.assertFalse(self.passes(start_city="Beijing"))
        english = {**QUERY, "start_city": "Nanjing", "target_city": "Shanghai"}
        self.assertTrue(self.passes(query=english))
