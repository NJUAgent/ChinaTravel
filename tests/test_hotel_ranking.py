import contextlib
import io
import unittest

import pandas as pd

from chinatravel.agent.nesy_agent.rule_driven_rec import RuleDrivenAgent


class HotelRankingTests(unittest.TestCase):
    def test_ranking_returns_row_positions_when_ids_have_gaps(self):
        hotels = pd.DataFrame(
            {"id": [0, 440, 497], "name": ["A", "B", "C"], "price": [300, 100, 200]},
            index=[0, 440, 497],
        )
        with contextlib.redirect_stdout(io.StringIO()):
            ranking = RuleDrivenAgent.ranking_hotel(None, hotels, {})
        self.assertEqual(ranking, [1, 2, 0])
        self.assertEqual(hotels.iloc[ranking]["price"].tolist(), [100, 200, 300])


if __name__ == "__main__":
    unittest.main()
