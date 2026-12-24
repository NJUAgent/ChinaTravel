import json
import math
import unittest
from pathlib import Path
from unittest.mock import patch

from chinatravel.agent.nesy_verifier.verifier import commonsense_constraint_nl as feedback
from chinatravel.symbol_verification import commonsense_constraint as checks
from chinatravel.symbol_verification import concept_func


def example(lang):
    folder = "plan_for_check_en" if lang == "en" else "plan_for_check"
    path = Path(__file__).resolve().parents[1] / "chinatravel/agent/nesy_agent" / folder
    return json.loads((path / "day3.json").read_text(encoding="utf-8"))


class FeedbackLanguageTests(unittest.TestCase):
    def tearDown(self):
        checks._set_tool_lang("zh")
        concept_func.set_concept_func_lang("zh")

    def test_alternating_languages_and_transport_lists(self):
        for lang in ("en", "zh", "en"):
            plan = example(lang)
            with self.subTest(lang=lang):
                self.assertEqual(feedback.collect_commonsense_constraints_error(plan, plan), [])
                legs = plan["itinerary"][0]["activities"][1]["transports"]
                legs[1]["cost"] += 2
                self.assertTrue(feedback.collect_transport_error(plan, plan))

    def test_compact_metro(self):
        for lang in ("en", "zh"):
            plan = example(lang)
            dinner = plan["itinerary"][0]["activities"][1]
            legs = dinner["transports"]
            transfer = {
                "from": legs[0]["start"], "to": legs[-1]["end"], "mode": "metro",
                "start_time": legs[0]["start_time"], "end_time": legs[-1]["end_time"],
                "cost": sum(leg["cost"] for leg in legs),
            }
            dinner["transports"] = transfer
            partial = {"itinerary": [{"activities": [dinner]}]}
            self.assertEqual(feedback.collect_transport_error(plan, partial), [])
            transfer["cost"] += 2
            self.assertTrue(feedback.collect_transport_error(plan, partial))
            with patch.object(feedback.Transportation, "goto", return_value="No solution"):
                errors = feedback.collect_transport_error(plan, partial)
                self.assertIn("unavailable", errors[0])

    def test_mixed_language_batch(self):
        plans = {lang: example(lang) for lang in ("en", "zh")}
        macro, micro, table = feedback.evaluate_commonsense_constraints(list(plans), plans, plans)
        self.assertEqual((macro, micro), (100, 100))
        self.assertEqual(len(table), 2)

    def test_chinese_concepts_after_english_query(self):
        concept_func.set_concept_func_lang("en")
        plan = example("zh")
        dinner = plan["itinerary"][0]["activities"][1]
        self.assertNotEqual(concept_func.restaurant_type(dinner, plan["target_city"]), "empty")

    def test_missing_city_and_empty_trip(self):
        self.assertTrue(feedback.collect_attractions_error({"target_city": "Unknown"}, {}))
        self.assertTrue(feedback.collect_intercity_transport_error(example("en"), {"itinerary": []}))

    def test_ticket_prices_match_in_both_verifiers(self):
        for lang, city in (("en", "Shanghai"), ("zh", "上海")):
            checks._set_tool_lang(lang)
            venues = checks.attractions.data[city]
            venue = venues[venues.price == 29.8].iloc[0]
            activity = dict(type="attraction", position=venue["name"], tickets=3,
                            start_time=venue.opentime, end_time=venue.endtime)
            plan = {"itinerary": [{"activities": [activity]}]}
            query = {"target_city": city}
            for price, cost, flags in [
                (29.8, 89.4, (0, 0)),
                (math.nextafter(29.8, math.inf), 89.4, (0, 0)),
                (29, 87, (1, 0)),
                (29.81, 89.43, (1, 0)),
                (29.8, 89.3, (0, 0)),
                (29.8, 89.51, (0, 1)),
            ]:
                with self.subTest(lang=lang, price=price, cost=cost):
                    activity.update(price=price, cost=cost)
                    result, _ = checks.Is_attractions_correct(query, plan)
                    self.assertEqual(tuple(result.iloc[0, -2:]), flags)
                    errors = feedback.collect_attractions_error(query, plan)
                    self.assertEqual(bool(errors), any(flags))
