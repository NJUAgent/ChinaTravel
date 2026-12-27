"""Per-attempt observations for the NeSy evaluation runner."""

from contextlib import contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import resource
import sys
import tempfile
import time
from uuid import uuid4


_current = ContextVar("evaluation_attempt", default=None)
_phase = ContextVar("evaluation_phase", default=None)


@contextmanager
def attempt(uid, directory, metadata):
    record = {"schema_version": 1, "uid": uid, "attempt_id": uuid4().hex, **metadata}
    record["phases"] = {}
    token = _current.set(record)
    started = time.perf_counter()
    try:
        yield record
    except BaseException as error:
        record["status"] = "interrupted" if isinstance(error, KeyboardInterrupt) else "error"
        record["exception_type"] = type(error).__name__
        raise
    finally:
        record["query_wall_sec"] = time.perf_counter() - started
        record["worker_peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        _current.reset(token)
        try:
            directory = Path(directory)
            directory.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as stream:
                temporary = Path(stream.name)
                try:
                    json.dump(record, stream, allow_nan=False)
                    stream.flush()
                    temporary.replace(directory / f"{uid}.{record['attempt_id']}.json")
                finally:
                    temporary.unlink(missing_ok=True)
        except (OSError, ValueError) as error:
            print(f"Telemetry write failed for {uid}: {error}", file=sys.__stderr__)


@contextmanager
def phase(name):
    record = _current.get()
    if record is None:
        yield
        return
    values = {"llm_calls": 0, "llm_call_wall_sec": 0.0}
    record["phases"][name] = values
    token = _phase.set(values)
    wall, cpu = time.perf_counter(), time.process_time()
    try:
        yield
    except BaseException:
        record["failure_phase"] = name
        raise
    finally:
        values["wall_sec"] = time.perf_counter() - wall
        values["process_cpu_sec"] = time.process_time() - cpu
        _phase.reset(token)


@contextmanager
def model_call():
    values = _phase.get()
    if values is None:
        yield
        return
    values["llm_calls"] += 1
    started = time.perf_counter()
    try:
        yield
    finally:
        values["llm_call_wall_sec"] += time.perf_counter() - started


@contextmanager
def http_attempt(retry=False):
    values = _phase.get()
    if values is None:
        yield
        return
    values["http_attempts"] = values.get("http_attempts", 0) + 1
    values["http_retries"] = values.get("http_retries", 0) + int(retry)
    started = time.perf_counter()
    try:
        yield
    finally:
        values["http_wall_sec"] = values.get("http_wall_sec", 0.0) + time.perf_counter() - started


@contextmanager
def retry_backoff():
    started = time.perf_counter()
    try:
        yield
    finally:
        values = _phase.get()
        if values is not None:
            values["retry_backoff_sec"] = values.get("retry_backoff_sec", 0.0) + time.perf_counter() - started


def search_stop(reason, budget_sec=None, elapsed_sec=None, model_wait_sec=None):
    record = _current.get()
    if record is not None:
        record["search_stop"] = {
            "reason": reason,
            "budget_sec": budget_sec,
            "budget_clock_elapsed_sec": elapsed_sec,
            "model_wait_credited_sec": model_wait_sec,
        }


def search_progress(agent):
    record = _current.get()
    if record is not None:
        record["search_progress"] = {
            name: getattr(agent, name)
            for name in ("search_nodes", "backtrack_count", "constraints_validation_count")
        }


def worker_metadata():
    return {
        "pid": os.getpid(),
        "cpu_affinity": sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
        "threads": {name: os.environ.get(name) for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")},
    }
