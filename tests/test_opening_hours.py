import unittest

from chinatravel.agent.nesy_verifier.verifier import commonsense_constraint_nl as feedback
from chinatravel.environment.opening_hours import (
    breakfast_overlaps_service,
    can_start_visit,
    daily_window,
    meal_window,
    opening_minutes,
    visit_during_opening_hours,
)
from chinatravel.symbol_verification import commonsense_constraint as checks


class OpeningHoursTests(unittest.TestCase):
    def test_overnight_intervals(self):
        for start, end, expected in [
            ("00:00", "02:00", True),
            ("01:30", "02:01", False),
            ("02:00", "02:01", False),
            ("01:00", "18:00", False),
            ("16:59", "17:30", False),
            ("17:00", "24:00", True),
            ("23:30", "01:00", False),
            ("23:30", "25:00", False),
        ]:
            with self.subTest(start=start, end=end):
                self.assertEqual(visit_during_opening_hours("17:00", "02:00", start, end), expected)

    def test_opening_duration(self):
        self.assertEqual(opening_minutes("17:00", "02:00"), 540)
        self.assertEqual(opening_minutes("09:00", "18:00"), 540)
        self.assertEqual(opening_minutes("00:00", "00:00"), 1440)
        self.assertTrue(can_start_visit("17:00", "02:00", "01:00"))
        self.assertFalse(can_start_visit("17:00", "02:00", "15:00"))

    def test_endpoints(self):
        self.assertTrue(visit_during_opening_hours("00:00", "00:00", "00:00", "24:00"))
        self.assertTrue(visit_during_opening_hours("09:00", "18:00", "09:00", "18:00"))
        self.assertFalse(visit_during_opening_hours("17:00", "00:00", "00:00", "00:01"))
        self.assertFalse(can_start_visit("17:00", "02:00", "02:00"))
        self.assertTrue(can_start_visit("17:00", "02:00", "17:00"))
        self.assertEqual(daily_window("17:00", "02:00", "02:00"), ("17:00", "24:00"))

    def test_meal_windows(self):
        for meal, first, last in [
            ("breakfast", "06:00", "09:00"),
            ("lunch", "11:00", "14:00"),
            ("dinner", "17:00", "20:00"),
        ]:
            with self.subTest(meal=meal):
                self.assertEqual(meal_window("00:00", "00:00", "01:00", meal), (first, "24:00"))
                with self.assertRaises(ValueError):
                    meal_window("00:00", "00:00", last, meal)
        self.assertEqual(meal_window("17:00", "02:00", "01:00", "dinner"), ("17:00", "24:00"))
        self.assertFalse(breakfast_overlaps_service("07:00", "07:00"))
        self.assertFalse(breakfast_overlaps_service("08:00", "07:00"))

    def test_planners(self):
        from chinatravel.agent.nesy_agent.nesy_agent import NesyAgent
        from chinatravel.agent.UrbanTrip.tpc_agent import UrbanTrip

        for cls in (NesyAgent, UrbanTrip):
            agent = cls.__new__(cls)
            agent.query = {"people_number": 1}
            poi = dict(name="Venue", price=39.9, opentime="17:00", endtime="02:00")
            for kind, arrival, start, end in [
                ("dinner", "16:00", "17:00", "18:00"),
                ("dinner", "18:00", "18:00", "19:00"),
                ("attraction", "01:00", "01:00", "02:00"),
                ("attraction", "23:00", "23:00", "24:00"),
                ("attraction", "15:00", "17:00", "18:30"),
            ]:
                with self.subTest(agent=cls.__name__, kind=kind, arrival=arrival):
                    add = agent.add_attraction if kind == "attraction" else agent.add_restaurant
                    plan = add([{"activities": []}], kind, poi, 0, arrival, [])
                    activity = plan[0]["activities"][0]
                    self.assertEqual(activity["price"], 39.9)
                    self.assertEqual((activity["start_time"], activity["end_time"]), (start, end))


class VenueChecks(unittest.TestCase):
    def setUp(self):
        checks._set_tool_lang("zh")
        self.symbolic = {"target_city": "北京", "people_number": 1}

    def check_meal(self, meal, start, end, expected):
        row = checks.restaurants.data["北京"].query("id == 425").iloc[0]
        activity = dict(type=meal, position=row["name"], start_time=start, end_time=end,
                        price=row.price, cost=row.price, transports=[])
        plan = {"itinerary": [{"activities": [activity]}]}
        result, _ = checks.Is_restaurants_correct(self.symbolic, plan)
        self.assertEqual(set(result.columns[result.iloc[0] != 0]), expected)
        errors = feedback.collect_restaurants_error(self.symbolic, plan)
        self.assertEqual(bool(errors), bool(expected), errors)

    def test_breakfast(self):
        timing = {"Inappropriate Meal Times"}
        self.check_meal("breakfast", "06:00", "07:00", set())
        self.check_meal("breakfast", "05:30", "06:00", timing)
        self.check_meal("breakfast", "05:59", "06:01", set())
        self.check_meal("breakfast", "18:00", "19:00", timing)
        self.check_meal("breakfast", "06:30", "07:01", {"Visiting Restruants in their closed time"})

    def test_hotel_breakfast(self):
        hotel = checks.accommodation.data["北京"].iloc[0]["name"]
        for start, invalid in [("08:59", False), ("09:00", True)]:
            with self.subTest(start=start):
                activity = dict(type="breakfast", position=hotel, start_time=start,
                                end_time="09:30", price=0, cost=0, transports=[])
                plan = {"itinerary": [{"activities": [activity]}]}
                result, _ = checks.Is_restaurants_correct(self.symbolic, plan)
                self.assertEqual(result.iloc[0]["Inappropriate Meal Times"], int(invalid))
                self.assertEqual(bool(feedback.collect_restaurants_error(self.symbolic, plan)), invalid)

    def test_other_meals(self):
        self.check_meal("lunch", "13:59", "14:30", set())
        self.check_meal("dinner", "16:59", "17:01", set())
        self.check_meal("dinner", "20:00", "20:30", {"Inappropriate Meal Times"})

    def test_overnight_attraction(self):
        self.symbolic["target_city"] = "广州"
        activity = dict(type="attraction", position="珠江琶醍啤酒文化创意艺术区",
                        price=0, tickets=1, cost=0, start_time="01:00", end_time="02:00")
        plan = {"itinerary": [{"activities": [activity]}]}
        result, _ = checks.Is_attractions_correct(self.symbolic, plan)
        self.assertEqual(result.values.sum(), 0)
        self.assertEqual(feedback.collect_attractions_error(self.symbolic, plan), [])
