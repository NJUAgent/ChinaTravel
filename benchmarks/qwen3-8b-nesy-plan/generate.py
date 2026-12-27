"""Invoke run_exp.py with the archived Qwen3-8B request policy."""

import argparse
import hashlib
import json
import os
from http.client import HTTPException
from pathlib import Path
import random
import re
import runpy
import sys
import tempfile
import time
import traceback
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from unittest.mock import patch

from recheck import BUNDLE, ROOT, verify_sandbox

from chinatravel.agent import load_model
from chinatravel.agent.llms import AbstractLLM
from chinatravel.data import load_datasets
from chinatravel.evaluation.runtime_telemetry import http_attempt, retry_backoff


RETRIES = 3
MAX_RETRY_WAIT = 60


class ModelServerError(RuntimeError):
    """The model server gave no usable response, so the query has no result."""


class QwenBaseline(AbstractLLM):
    def __init__(self, tokenizer, endpoint):
        super().__init__()
        self.name = "Qwen3-8B"
        self.tokenizer = tokenizer
        self.endpoint = endpoint.rstrip("/")
        self.opener = build_opener(ProxyHandler({}))
        self.agent = None

    def _complete(self, request):
        """Return (text, output tokens), retrying only transient server failures."""
        started = time.time()
        for attempt in range(RETRIES + 1):
            attempt_started = time.time()
            wait = min(MAX_RETRY_WAIT, 5 * 2**attempt) * random.uniform(0.5, 1)
            try:
                with http_attempt(retry=attempt > 0), self.opener.open(request, timeout=300) as response:
                    completion = json.load(response)
                text = completion["choices"][0]["text"]
                tokens = completion["usage"]["completion_tokens"]
                if not isinstance(text, str) or not isinstance(tokens, int):
                    raise ValueError("Incomplete completion response")
            except HTTPError as error:
                if error.code not in (408, 429) and error.code < 500:
                    raise ModelServerError(f"Request rejected: {error}") from error
                failure = error
                retry_after = (error.headers or {}).get("Retry-After") or ""
                if retry_after.isdigit():
                    wait = min(MAX_RETRY_WAIT, max(wait, int(retry_after)))
            except (OSError, HTTPException, ValueError, LookupError, TypeError) as error:
                failure = error
            else:
                # Failed attempts must not use up the planner's search time.
                lost = attempt_started - started
                if attempt and hasattr(self.agent, "time_before_search"):
                    self.agent.time_before_search += lost
                    self.agent.llm_inference_time_count -= lost
                return text, tokens
            print(f"Model request attempt {attempt + 1}/{RETRIES + 1} failed: {failure!r}", file=sys.__stderr__)
            if attempt < RETRIES:
                with retry_backoff():
                    time.sleep(wait)
        raise ModelServerError(f"No usable response after {RETRIES + 1} attempts: {failure!r}") from failure

    def _get_response(self, messages, one_line, json_mode):
        from json_repair import repair_json

        prompt = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=True
        )
        length = len(self.tokenizer(prompt)["input_ids"])
        self.input_token_count += length
        self.input_token_maxx = max(self.input_token_maxx, length)
        if length >= 8192:
            return str({"error": "Input prompt is longer than 8192 tokens."})
        request = Request(
            self.endpoint + "/v1/completions",
            data=json.dumps(
                {
                    "model": self.name, "prompt": prompt, "max_tokens": min(4096, 8192 - length),
                    "temperature": 0.6, "top_p": 0.95, "top_k": 20,
                }
            ).encode(),
            headers={"Content-Type": "application/json"},
        )
        content, output_tokens = self._complete(request)
        self.output_token_count += output_tokens
        thought = re.match(r"<think>\n(.+)</think>\n\n", content, flags=re.DOTALL)
        content = content[thought.end():] if thought else content.strip()
        try:
            if json_mode:
                return repair_json(content, ensure_ascii=False)
            return content.split("\n")[0] if one_line else content
        except Exception:
            return '{"error": "Request with specific format failed, please try again."}'


def atomic_save(json_data, file_path):
    target = Path(file_path)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=target.parent, prefix=f".{target.name}.", delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(json_data, stream, ensure_ascii=False, indent=4, cls=load_datasets.NpEncoder)
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    from datasets import load_dataset
    from transformers import AutoTokenizer

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--shards", type=int, default=1)
    parser.add_argument("run_exp_args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    argv = args.run_exp_args
    if argv and argv[0] == "--":
        argv = argv[1:]
    run_parser = argparse.ArgumentParser(add_help=False)
    run_parser.add_argument("--splits", choices=("easy", "human"), required=True)
    run_parser.add_argument("--agent", choices=("LLMNeSy",), required=True)
    run_parser.add_argument("--llm", choices=("Qwen3-8B",), required=True)
    run_parser.add_argument("--lang", choices=("zh",), default="zh")
    run_parser.add_argument("--oracle_translation", action="store_true")
    run_parser.add_argument("--index")
    run_parser.add_argument("--skip", type=int, choices=(0, 1), default=0)
    run_args = run_parser.parse_args(argv)
    split = run_args.splits
    if not 0 <= args.shard < args.shards:
        parser.error("Expected 0 <= shard < shards")

    manifest = json.loads((BUNDLE / "manifest.json").read_text())
    hashes = json.loads((BUNDLE / manifest["sandbox_zh_file_manifest"]).read_text())
    verify_sandbox(ROOT / "chinatravel/environment/database", hashes)
    csv = args.query_dir.resolve() / f"{split}.csv"
    if hashlib.sha256(csv.read_bytes()).hexdigest() != manifest["datasets"][split][f"{split}_csv_sha256"]:
        raise ValueError("Query CSV SHA-256 mismatch")
    records = load_dataset("csv", data_files=str(csv), split="train").to_list()
    expected = set((ROOT / f"chinatravel/evaluation/default_splits/{split}.txt").read_text().splitlines())
    if len(records) != len(expected) or {record["uid"] for record in records} != expected:
        raise ValueError("Unexpected query UIDs")
    shard = records[args.shard::args.shards]
    if run_args.index and run_args.index not in {record["uid"] for record in shard}:
        parser.error("Index must belong to the selected shard")

    output = args.output_dir.resolve()
    model = QwenBaseline(AutoTokenizer.from_pretrained(str(args.model_dir.resolve())), args.endpoint)
    original_runtime = load_model.create_agent_runtime
    # Prepare shared directories before workers enter the planner's cache setup.
    for name in ("LLMNeSy_Qwen3-8B", "LLMNeSy_Qwen3-8B_oracletranslation", "translation_Qwen3-8B_reflect"):
        (output / "cache" / name).mkdir(parents=True, exist_ok=True)

    def runtime(*positional, **kwargs):
        kwargs["project_root_path"] = str(output)
        instance = original_runtime(*positional, **kwargs)
        original_run = instance.agent.run
        model.agent = instance.agent

        def run(query, *run_positional, **run_kwargs):
            stdout, stderr = sys.stdout, sys.stderr
            try:
                return original_run(query, *run_positional, **run_kwargs)
            except ModelServerError as error:
                print(f"{query['uid']}: {error}. No result saved; rerun with --skip 1.", file=stderr)
                raise
            except (KeyError, ValueError, TypeError, IndexError, AttributeError) as error:
                traceback.print_exc(file=stderr)
                return False, {
                    "uid": query["uid"], "status": "skipped", "error_type": type(error).__name__,
                    "error_info": str(error), "all_constraints_pass": 0,
                }
            finally:
                sys.stdout, sys.stderr = stdout, stderr

        instance.agent.run = run
        return instance

    os.chdir(ROOT)
    with (
        patch.object(load_model, "init_llm", return_value=model),
        patch.object(load_model, "create_agent_runtime", side_effect=runtime),
        patch.object(load_datasets, "_read_huggingface_split", return_value=shard),
        patch.object(load_datasets, "save_json_file", side_effect=atomic_save),
        patch.object(sys, "argv", ["run_exp.py", *argv]),
    ):
        runpy.run_path(str(ROOT / "run_exp.py"), run_name="__main__")


if __name__ == "__main__":
    main()
