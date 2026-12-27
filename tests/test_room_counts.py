import unittest

from chinatravel.symbol_verification import commonsense_constraint as commonsense

INFORMATION = "Incorrect Information of Accommodation on price or room type"
ROOM_RULE = (
    "result=True\nfor activity in allactivities(plan):\n"
    "  if activity_type(activity)=='accommodation' and room_count(activity)!=1: result=False"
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
        table, _ = commonsense.Is_hotels_correct(query, {"itinerary": [{"activities": [activity]}]})
        return table[INFORMATION].iloc[0] == 0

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

    def test_room_type_must_match_the_hotel(self):
        self.assertFalse(self.passes(2, 1, 1, room_type=2))
        self.assertFalse(self.passes(2, 1, 2, room_type=1))
