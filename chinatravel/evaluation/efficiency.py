"""Summarize optional efficiency telemetry from saved plans."""

from collections.abc import Mapping
from math import isfinite
from numbers import Real
from pathlib import Path

import pandas as pd


METRICS = (
    "search_nodes",
    "backtrack_count",
    "constraints_validation_count",
    "input_token_count",
    "output_token_count",
    "input_token_maxx",
    "llm_rec_count",
    "llm_rec_format_error_count",
    "search_time_sec",
    "llm_inference_time_sec",
    "search_minus_model_wait_sec",
)


def _read_measurement(record, metric):
    value = record.get(metric)
    if isinstance(value, Real) and not isinstance(value, bool) and isfinite(value) and value >= 0:
        return value
    return None


def save_efficiency_metrics(output_dir, query_ids, queries, plans):
    """Write per-query measurements and summaries with explicit sample coverage."""
    rows = []
    for uid in query_ids:
        record = plans.get(uid)
        status = "missing_or_empty"
        if isinstance(record, Mapping) and record:
            status = record.get("status", "saved")
        else:
            record = {}

        row = {"uid": uid, "days": queries.get(uid, {}).get("days"), "status": status}
        row.update({metric: _read_measurement(record, metric) for metric in METRICS[:-1]})
        # This is elapsed wall time outside measured model calls, not process CPU time.
        search, wait = row["search_time_sec"], row["llm_inference_time_sec"]
        row["search_minus_model_wait_sec"] = (
            search - wait if search is not None and wait is not None and wait <= search else None
        )
        rows.append(row)

    detail = pd.DataFrame(rows, columns=("uid", "days", "status", *METRICS))
    summary = []
    for metric in METRICS:
        values = detail[metric].dropna().astype(float)
        row = {"metric": metric, "expected": len(detail), "n": len(values)}
        if len(values):
            row.update(
                p50=values.quantile(0.5),
                p90=values.quantile(0.9),
                mean=values.mean(),
                total=values.sum(),
                maximum=values.max(),
            )
        summary.append(row)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    detail.to_csv(output_dir / "efficiency_per_query.csv", index=False)
    pd.DataFrame(
        summary, columns=("metric", "expected", "n", "p50", "p90", "mean", "total", "maximum")
    ).to_csv(output_dir / "efficiency_summary.csv", index=False)
