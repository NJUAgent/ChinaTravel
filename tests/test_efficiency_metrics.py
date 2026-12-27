import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from chinatravel.evaluation.efficiency import save_efficiency_metrics


class EfficiencyMetricsTest(unittest.TestCase):
    def test_saved_zero_and_missing_measurements(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            save_efficiency_metrics(
                path,
                ["a", "b", "skipped", "missing"],
                {},
                {
                    "a": {"search_nodes": 0, "search_time_sec": 4, "llm_inference_time_sec": 3},
                    "b": {"search_nodes": 10},
                    "skipped": {"status": "skipped"},
                },
            )
            with (path / "efficiency_per_query.csv").open() as stream:
                detail = {row["uid"]: row for row in csv.DictReader(stream)}
            with (path / "efficiency_summary.csv").open() as stream:
                summary = {row["metric"]: row for row in csv.DictReader(stream)}

            self.assertEqual(detail["skipped"]["status"], "skipped")
            self.assertEqual(detail["missing"]["search_nodes"], "")
            self.assertEqual(summary["search_nodes"]["expected"], "4")
            self.assertEqual(summary["search_nodes"]["n"], "2")
            self.assertEqual(float(summary["search_nodes"]["p90"]), 9)
            self.assertEqual(float(summary["search_minus_model_wait_sec"]["total"]), 1)
            self.assertEqual(summary["output_token_count"]["total"], "")
