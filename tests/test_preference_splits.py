import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from chinatravel.evaluation.rank import CompareError, rank


class SplitRanking(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.queries = {}
        loader = patch("chinatravel.data.load_datasets.load_query", side_effect=self.load_split)
        loader.start()
        self.addCleanup(loader.stop)

    def load_split(self, args):
        queries = self.queries[args.splits]
        return list(queries), queries

    def write_scores(self, split, method, rows):
        folder = self.root / f"splits_{split}" / method
        folder.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(folder / "preference.csv", index=False)

    def test_two_splits_with_shared_uid(self):
        for split, op in [("a", "minimize"), ("b", "maximize")]:
            program = f"{op} value\nvalue = 1"
            self.queries[split] = {"001": {"preference_py": [program] if split == "a" else program}}
            for method, value in [("one", 1), ("two", 2), ("missing", None)]:
                self.write_scores(split, method, [{"data_id": "001", "concept": value}])
        result = rank(["one", "two", "missing"], ["a", "b"], results_dir=self.root)
        self.assertEqual(result["a/value"].tolist(), [1, 2, 3])
        self.assertEqual(result["b/value"].tolist(), [2, 1, 3])
        self.assertEqual(result["avg"].tolist(), [1.5, 1.5, 3])

    def test_inverse_preferences(self):
        labels = ["more outdoor attractions", "more unpopular attractions"]
        self.queries["legacy"] = {"uid": {"preference_en": labels}}
        for method, value in [("one", 0), ("two", 1)]:
            row = dict(data_id="uid", indoor_attraction_ratio=value, popular_attraction_ratio=value)
            self.write_scores("legacy", method, [row])
        result = rank(["one", "two"], ["legacy"], results_dir=self.root)
        for label in labels:
            self.assertEqual(result[label].tolist(), [1, 2])

    def test_missing_result(self):
        self.queries["a"] = {"uid": {}}
        self.write_scores("a", "one", [{"data_id": "other", "concept": 1}])
        with self.assertRaises(CompareError):
            rank(["one"], ["a"], results_dir=self.root)


class PreferenceValues(unittest.TestCase):
    def test_average_trip_excludes_empty_transfers(self):
        from chinatravel.evaluation import preference

        trip = {"start_time": "11:00", "end_time": "11:30"}
        day = {"activities": [{"transports": []}, {"transports": [trip]}]}
        self.assertEqual(preference.convenient_transport({"itinerary": [day]}), 30)
        self.assertEqual(preference.convenient_transport({"itinerary": []}), -1)

    def test_hotels_and_unavailable_route(self):
        from chinatravel.evaluation import preference

        plan = {"target_city": "北京", "itinerary": [
            {"activities": [{"type": "accommodation", "position": name}]}
            for name in ["A", "B"]
        ]}
        with patch.object(preference, "_goto", side_effect=[[{"distance": 2}], [{"distance": 6}]]):
            self.assertEqual(preference.near_poi(plan, ["C"]), 4)
        for missing in ([], "unknown", None):
            with patch.object(preference, "_goto", return_value=missing):
                self.assertEqual(preference.near_poi(plan, ["C"]), -1)

    def test_unavailable_ratios(self):
        from chinatravel.evaluation import preference

        plan = {"itinerary": []}
        for metric in (preference.meal_cost_ratio, preference.accommodation_cost_ratio,
                       preference.attraction_cost_ratio, preference.attraction_count):
            self.assertEqual(metric(plan), -1)
