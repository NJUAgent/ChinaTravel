import json
from pathlib import Path
import tempfile
import unittest

from chinatravel.evaluation.runtime_telemetry import (
    attempt, http_attempt, model_call, phase, search_stop,
)


class RuntimeTelemetryTest(unittest.TestCase):
    def test_failed_attempt_keeps_phase_measurements_and_can_be_retried(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(TimeoutError):
                with attempt("query", directory, {}):
                    with phase("search"), model_call():
                        with http_attempt():
                            pass
                        with http_attempt(retry=True):
                            raise TimeoutError()
            with attempt("query", directory, {}) as record:
                with phase("search"):
                    search_stop("recursive_budget", 300, 310, 10)
                record["status"] = "completed"
            records = [json.loads(path.read_text()) for path in Path(directory).glob("*.json")]
            self.assertEqual(len(records), 2)
            failed = next(row for row in records if row["status"] == "error")
            self.assertEqual(failed["failure_phase"], "search")
            self.assertEqual(failed["phases"]["search"]["http_attempts"], 2)
            self.assertEqual(failed["phases"]["search"]["http_retries"], 1)
            self.assertEqual(failed["phases"]["search"]["llm_calls"], 1)
            self.assertGreaterEqual(failed["phases"]["search"]["process_cpu_sec"], 0)
            saved = next(row for row in records if row["status"] == "completed")
            self.assertEqual(saved["search_stop"]["reason"], "recursive_budget")
            self.assertEqual(saved["search_stop"]["model_wait_credited_sec"], 10)
            self.assertNotIn("http_attempts", saved["phases"]["search"])
