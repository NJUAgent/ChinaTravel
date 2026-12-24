import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from chinatravel.data import load_datasets


def write_query(path, uid, marker):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "uid": uid,
                "hard_logic_py": [],
                "nature_language": marker,
            }
        ),
        encoding="utf-8",
    )


class LocalQueryResolutionTests(unittest.TestCase):
    def make_root(self, temp_name, split, uids):
        root = Path(temp_name)
        split_file = (
            root
            / "chinatravel"
            / "evaluation"
            / "default_splits"
            / f"{split}.txt"
        )
        split_file.parent.mkdir(parents=True, exist_ok=True)
        split_file.write_text("\n".join(uids) + "\n", encoding="utf-8")
        return root

    def test_named_english_split_cannot_be_shadowed_by_other_directories(self):
        with tempfile.TemporaryDirectory() as temp_name:
            root = self.make_root(temp_name, "phase", ["uid-1"])
            data_root = root / "chinatravel" / "data" / "en"
            write_query(data_root / "phase_EN" / "uid-1.json", "uid-1", "official")
            write_query(data_root / "other" / "uid-1.json", "uid-1", "shadow")
            args = SimpleNamespace(splits="phase", lang="en")

            with patch.object(load_datasets, "project_root_path", str(root)):
                query_ids, records = load_datasets.load_query_local(args)

            self.assertEqual(query_ids, ["uid-1"])
            self.assertEqual(records["uid-1"]["nature_language"], "official")

    def test_fallback_resolution_rejects_duplicate_uids(self):
        with tempfile.TemporaryDirectory() as temp_name:
            root = self.make_root(temp_name, "combined", ["uid-1"])
            data_root = root / "chinatravel" / "data" / "en"
            write_query(data_root / "first" / "uid-1.json", "uid-1", "first")
            write_query(data_root / "second" / "uid-1.json", "uid-1", "second")
            args = SimpleNamespace(splits="combined", lang="en")

            with patch.object(load_datasets, "project_root_path", str(root)):
                with self.assertRaisesRegex(ValueError, "ambiguous"):
                    load_datasets.load_query_local(args)

    def test_incomplete_named_split_fails_instead_of_mixing_directories(self):
        with tempfile.TemporaryDirectory() as temp_name:
            root = self.make_root(temp_name, "phase", ["uid-1", "uid-2"])
            data_root = root / "chinatravel" / "data" / "en"
            write_query(data_root / "phase_EN" / "uid-1.json", "uid-1", "official")
            write_query(data_root / "other" / "uid-2.json", "uid-2", "shadow")
            args = SimpleNamespace(splits="phase", lang="en")

            with patch.object(load_datasets, "project_root_path", str(root)):
                with self.assertRaisesRegex(ValueError, "every configured UID"):
                    load_datasets.load_query_local(args)


class HuggingFaceRecordTests(unittest.TestCase):
    """The published CSV files store list fields as text."""

    def load(self, record, split="preference1_base50", **options):
        with patch.object(
            load_datasets, "_read_huggingface_split", return_value=[record]
        ):
            _, records = load_datasets.load_query(
                SimpleNamespace(splits=split, lang="zh", **options)
            )
        return records[record["uid"]]

    def test_serialized_lists_are_decoded(self):
        program = "minimize value\nvalue = 1"
        record = self.load(
            {
                "uid": "uid-1",
                "nature_language": "[当前位置南京] 去苏州玩",
                "hard_logic_py": "['result=(day_count(plan)==1)']",
                "preference_en": "['less walk']",
                "preference_py": repr([program]),
            },
            oracle_translation=True,
        )
        self.assertEqual(record["hard_logic_py"], ["result=(day_count(plan)==1)"])
        self.assertEqual(record["preference_en"], ["less walk"])
        self.assertEqual(record["preference_py"], [program])
        self.assertEqual(record["nature_language"], "[当前位置南京] 去苏州玩")

    def test_single_preference_is_a_list(self):
        program = "maximize value\nvalue = 1"
        record = self.load(
            {"uid": "uid-1", "hard_logic_py": "[]", "preference_py": program},
            split="preference0_base50",
        )
        self.assertEqual(record["preference_py"], [program])
        self.assertNotIn("hard_logic_py", record)

    def test_constraints_that_are_not_a_list_are_rejected(self):
        for value in ("result=True", None):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "uid-1"):
                    self.load({"uid": "uid-1", "hard_logic_py": value}, split="easy")

    def test_malformed_list_names_the_record_and_field(self):
        with self.assertRaisesRegex(ValueError, "hard_logic_py.*uid-1"):
            self.load({"uid": "uid-1", "hard_logic_py": "['unclosed"}, split="easy")


if __name__ == "__main__":
    unittest.main()
