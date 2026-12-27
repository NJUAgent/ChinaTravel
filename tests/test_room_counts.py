import unittest

from chinatravel.agent.nesy_verifier.verifier import commonsense_constraint_nl as feedback
from chinatravel.symbol_verification import commonsense_constraint as commonsense

INFORMATION = "Incorrect Information of Accommodation on price or room type"
ROOM_RULE = (
    "result=True\nfor activity in allactivities(plan):\n"
    "  if activity_type(activity)=='accommodation' and room_count(activity)!=1: result=False"
)
EITHER_RULE = (
    "result_list=[]\n" + ROOM_RULE + "\nresult_list.append(result)\n"
    "result=(day_count(plan)==2)\nresult_list.append(result)\n"
    "result=False\nfor r in result_list:\n  result=result or r"
)
TYPE_RULE = ROOM_RULE.replace("room_count(activity)!=1", "room_type(activity)!=1")


class RoomCountTest(unittest.TestCase):
    def setUp(self):
        commonsense._set_tool_lang("zh")
        hotels = commonsense.accommodation.data["南京"]
        self.hotels = {beds: hotels[hotels["numbed"] == beds].iloc[0] for beds in (1, 2)}

    def passes(self, people, rooms, beds, rules=(), room_type=None):
        hotel = self.hotels[beds]
        price = int(hotel["price"])
        activity = {
            "type": "accommodation", "position": hotel["name"], "price": price,
            "rooms": rooms, "room_type": room_type or beds, "cost": price * rooms,
        }
        query = {"target_city": "南京", "people_number": people, "hard_logic_py": list(rules)}
        plan = {"itinerary": [{"activities": [activity]}]}
        table, _ = commonsense.Is_hotels_correct(query, plan)
        passed = table[INFORMATION].iloc[0] == 0
        self.assertEqual(feedback.collect_hotels_error(query, plan) == [], passed)
        return passed

    def test_unspecified_count_holds_two_people_per_room(self):
        for beds in (1, 2):
            for people, fewest in ((1, 1), (2, 1), (3, 2), (4, 2), (5, 3), (7, 4)):
                with self.subTest(beds=beds, people=people):
                    self.assertTrue(self.passes(people, fewest, beds))
                    self.assertTrue(self.passes(people, people, beds))
                    self.assertFalse(self.passes(people, fewest - 1, beds))
                    self.assertFalse(self.passes(people, -1, beds))

    def test_requested_type_does_not_fix_the_count(self):
        self.assertFalse(self.passes(4, 1, 1, [TYPE_RULE]))
        self.assertTrue(self.passes(4, 2, 1, [TYPE_RULE]))

    def test_requested_count_is_left_to_the_hard_constraint(self):
        self.assertTrue(self.passes(3, 1, 2, [ROOM_RULE]))
        self.assertFalse(self.passes(3, 0, 2, [ROOM_RULE]))

    def test_a_count_inside_an_alternative_does_not_fix_it(self):
        self.assertFalse(self.passes(3, 1, 2, [EITHER_RULE]))
        self.assertTrue(self.passes(3, 2, 2, [EITHER_RULE]))
        self.assertTrue(self.passes(3, 1, 2, [EITHER_RULE, ROOM_RULE]))

    def test_whole_numbers_may_be_floats(self):
        self.assertTrue(self.passes(3, 2.0, 2))
        for rooms in (1.0, 2.5, True, float("nan"), float("inf")):
            with self.subTest(rooms=rooms):
                self.assertFalse(self.passes(3, rooms, 2))

    def test_feedback_reports_missing_or_invalid_rooms(self):
        hotel = self.hotels[1]
        query = {"target_city": "南京", "people_number": 2, "hard_logic_py": []}
        for rooms in ({}, {"rooms": None}, {"rooms": "one"}):
            with self.subTest(rooms=rooms):
                activity = {
                    "type": "accommodation", "position": hotel["name"], "price": int(hotel["price"]),
                    "room_type": 1, "cost": int(hotel["price"]), **rooms,
                }
                errors = feedback.collect_hotels_error(query, {"itinerary": [{"activities": [activity]}]})
                self.assertIn("Cost and rooms information should be provided. [cost = price * rooms]", errors)

    def test_feedback_reports_a_charged_hotel_breakfast(self):
        activity = {
            "type": "breakfast", "position": self.hotels[1]["name"], "price": 20, "cost": 40,
            "start_time": "07:30", "end_time": "08:00",
        }
        query = {"target_city": "南京", "people_number": 2, "hard_logic_py": []}
        errors = feedback.collect_restaurants_error(query, {"itinerary": [{"activities": [activity]}]})
        self.assertIn("Have breakfast at hotel in day 1, price should be 0", errors)
        self.assertFalse([error for error in errors if "shoud provide the price" in error])

    def test_room_type_must_match_the_hotel(self):
        self.assertFalse(self.passes(2, 1, 1, room_type=2))
        self.assertFalse(self.passes(2, 1, 2, room_type=1))
