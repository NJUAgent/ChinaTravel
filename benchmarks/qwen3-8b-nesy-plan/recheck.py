"""Re-score the archived plans using a pinned, locally downloaded query snapshot."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

BUNDLE = Path(__file__).resolve().parent
ROOT = BUNDLE.parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", choices=("easy-default", "easy-oracle", "human-default", "human-oracle"))
    parser.add_argument("--query-dir", type=Path, required=True, help="Directory containing the official CSV files")
    parser.add_argument("--output-dir", type=Path, required=True, help="New directory for restored results and scores")
    args = parser.parse_args()

    from datasets import load_dataset
    from chinatravel.data import load_datasets

    manifest = json.loads((BUNDLE / "manifest.json").read_text())
    run = manifest["runs"][args.run]
    split, method = run["split"], run["method"]
    archived = (BUNDLE / run["file"]).read_bytes()
    if hashlib.sha256(archived).hexdigest() != run["sha256"]:
        raise ValueError("Result archive SHA-256 mismatch")
    csv = (args.query_dir / f"{split}.csv").resolve()
    if hashlib.sha256(csv.read_bytes()).hexdigest() != manifest["datasets"][split][f"{split}_csv_sha256"]:
        raise ValueError("Query CSV SHA-256 mismatch")

    queries = load_dataset("csv", data_files=str(csv), split="train").to_list()
    uids = {row["uid"] for row in queries}
    records = [json.loads(line) for line in archived.splitlines()]
    if len(records) != len(uids) or len(uids) != run["count"] or {row["uid"] for row in records} != uids:
        raise ValueError("Result and query UIDs do not match")

    output = args.output_dir.resolve()
    output.mkdir(parents=True)
    results = output / "results" / method
    results.mkdir(parents=True)
    for record in records:
        if Path(record["uid"]).name != record["uid"]:
            raise ValueError("Invalid result UID")
        (results / f"{record['uid']}.json").write_text(
            json.dumps(record["result"], ensure_ascii=False), encoding="utf-8"
        )
    schema = output / "chinatravel/evaluation/output_schema.json"
    schema.parent.mkdir(parents=True)
    schema.write_bytes((ROOT / "chinatravel/evaluation/output_schema.json").read_bytes())
    os.chdir(output)
    sys.argv = ["eval_exp.py", "--splits", split, "--method", method, "--lang", "zh"]
    with patch.object(load_datasets, "_read_huggingface_split", return_value=queries):
        runpy.run_path(str(ROOT / "eval_exp.py"), run_name="__main__")


if __name__ == "__main__":
    main()
