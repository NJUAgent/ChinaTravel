import math
import unittest

from chinatravel.evaluation.rank import CompareError, get_rank_with_value


class PreferenceRanking(unittest.TestCase):
    def test_invalid_values_follow_valid_ties(self):
        values = [-1, 5, 5, 10, -1]
        self.assertEqual(get_rank_with_value(values, "min"), [4, 1, 1, 3, 4])
        self.assertEqual(get_rank_with_value(values, "max"), [4, 2, 2, 1, 4])

    def test_all_invalid_values_tie(self):
        for direction in ("min", "max"):
            self.assertEqual(get_rank_with_value([-1, -1], direction), [1, 1])

    def test_negative_valid_value(self):
        self.assertEqual(get_rank_with_value([-1, -2, 0], "max"), [3, 2, 1])

    def test_missing_numeric_value_stays_unranked(self):
        ranks = get_rank_with_value([5, math.nan, -1], "min")
        self.assertEqual(ranks[0], 1)
        self.assertTrue(math.isnan(ranks[1]))
        self.assertEqual(ranks[2], 2)

    def test_unknown_direction(self):
        with self.assertRaises(CompareError):
            get_rank_with_value([1], "other")

    def test_empty_and_single_results(self):
        for direction in ("min", "max"):
            self.assertEqual(get_rank_with_value([], direction), [])
            for value in (3, -1.0):
                self.assertEqual(get_rank_with_value([value], direction), [1])

    def test_negative_values_and_unbounded_scores(self):
        values = [-1.0, -2, 0, math.inf, -math.inf]
        self.assertEqual(get_rank_with_value(values, "min"), [5, 2, 3, 4, 1])
        self.assertEqual(get_rank_with_value(values, "max"), [5, 3, 2, 1, 4])

    def test_all_missing_scores_stay_unranked(self):
        ranks = get_rank_with_value([math.nan, math.nan], "min")
        self.assertTrue(all(math.isnan(rank) for rank in ranks))
