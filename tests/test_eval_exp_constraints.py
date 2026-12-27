import os
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd

from chinatravel.data import load_datasets


class EvalExpConstraintsTest(unittest.TestCase):
    def test_cli_keeps_published_constraints_for_scoring(self):
        root = Path(__file__).resolve().parents[1]
        row = {"uid": "example", "hard_logic_py": "['result = True']"}
        table = pd.DataFrame({"data_id": ["example"], "passed": [1]})

        def score_hard(ids, queries, plans, **kwargs):
            self.assertEqual(ids, ["example"])
            self.assertEqual(queries["example"]["hard_logic_py"], ["result = True"])
            return 100, 100, 100, 100, table, ids

        cwd = Path.cwd()
        with TemporaryDirectory() as temp:
            try:
                os.chdir(temp)
                with (
                    patch.object(sys, "argv", ["eval_exp.py", "--splits", "human", "--method", "example"]),
                    patch.object(load_datasets, "_read_huggingface_split", return_value=[row]),
                    patch("chinatravel.evaluation.utils.load_json_file", return_value={}),
                    patch("chinatravel.evaluation.schema_constraint.evaluate_schema_constraints", return_value=(100, table, ["example"])),
                    patch(
                        "chinatravel.evaluation.commonsense_constraint.evaluate_commonsense_constraints",
                        return_value=(100, 100, table, ["example"]),
                    ),
                    patch("chinatravel.evaluation.hard_constraint.evaluate_hard_constraints_v2", side_effect=score_hard),
                ):
                    result = runpy.run_path(str(root / "eval_exp.py"), run_name="__main__")
                self.assertEqual(result["all_pass_id"], ["example"])
            finally:
                os.chdir(cwd)
