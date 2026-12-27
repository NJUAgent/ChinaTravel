# Qwen3-8B NeSy-Plan baseline

Each row represents one run of the Chinese split using `LLMNeSy`. The default
variant translates the public question into symbolic constraints. The Oracle
variant receives the published constraints during generation and is reported
as a separate diagnostic. Both variants are scored against the same official
constraints.

## Leaderboard

The primary metric is the fraction of all split UIDs passing schema,
commonsense and hard-logic checks. P50 and P90 are per-query percentiles.

| Model / method | Split | Variant | Scored / telemetry | All pass | Search nodes P50 / P90 | Output tokens P50 / P90 |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Qwen3-8B / NeSy-Plan | easy | Default | 300 / 300 | **71.33% (214/300)** | 9,156 / 1,181,351 | 29,067 / 3,597,229 |
| Qwen3-8B / NeSy-Plan | easy | Oracle | 300 / 300 | **76.67% (230/300)** | 4,102 / 1,140,804 | 19,187 / 1,128,907 |
| Qwen3-8B / NeSy-Plan | human | Default | 154 / 153 | **57.14% (88/154)** | 297,499 / 1,196,479 | 145,280 / 2,200,429 |
| Qwen3-8B / NeSy-Plan | human | Oracle | 154 / 154 | **59.74% (92/154)** | 12,593 / 1,205,657 | 28,764 / 2,221,972 |

| Metric | Easy default | Easy Oracle | Human default | Human Oracle |
| --- | ---: | ---: | ---: | ---: |
| Schema pass rate | 89.00% | 88.00% | 79.22% | 76.62% |
| Commonsense micro / macro | 89.00% / 89.00% | 88.00% / 88.00% | 81.02% / 79.22% | 78.50% / 76.62% |
| Hard logic micro / macro | 84.93% / 71.33% | 85.81% / 76.67% | 75.55% / 57.14% | 72.91% / 59.74% |
| Conditional hard logic micro / macro | 84.93% / 71.33% | 85.81% / 76.67% | 73.94% / 57.14% | 71.30% / 59.74% |
| Backtracks P50 / P90 | 3,407 / 724,015 | 1,409 / 689,827 | 154,736 / 704,943 | 4,378 / 769,448 |
| Constraint validations P50 / P90 | 1 / 3,581 | 1 / 2,333 | 1 / 3,687 | 1 / 2,397 |
| Input tokens P50 / P90 | 23,528 / 1,682,889 | 10,573 / 550,204 | 100,023 / 1,320,200 | 16,098 / 1,231,965 |
| LLM recommendations P50 / P90 | 19 / 3,878 | 13 / 1,343 | 161 / 2,907 | 26 / 2,743 |
| Recommendation format errors P50 / P90 | 2 / 9 | 2 / 6 | 2 / 8.8 | 2 / 6 |
| No agent-accepted plan, search wall time >300 s | 138 | 69 | 95 | 61 |

Micro counts individual checks. Macro requires all checks of that type to
pass for the query. Conditional hard logic counts successes only for
commonsense-passing plans and retains the full denominator. The default token
counts include executed translation calls. Recommendation counts are the
agent's counters and do not cover every HTTP request.

The human default run contains one skipped query, `h20241029143533982475`.
Translation selected Barcelona, while the planning destination in the source
record is Beijing. The record remains a failure in the quality denominator
and has no efficiency measurements. The runner records `time_out_flag` on its fallback path when no plan passed
its own checks and search wall time exceeded 300 seconds. The archive does
not distinguish a cutoff from an exhausted search. Returned fallback plans
are still evaluated.

## Execution environment

- Intel Xeon Platinum 8458P, 88 physical cores and 176 logical CPUs, with
  approximately 2 TiB host RAM. Planner processes were not pinned to specific
  cores. `OMP_NUM_THREADS=2` and `OPENBLAS_NUM_THREADS=1`.
- Three H800 80 GB GPUs for easy and two for human. Each ran one BF16 Qwen3-8B
  replica on vLLM 0.8.5. The two variants shared each replica, with up to six
  concurrent planner workers per variant per GPU.
- Thinking enabled, temperature 0.6, top-p 0.95, top-k 20, 8,192 context
  tokens, up to 4,096 generated tokens per request, GPU memory utilization
  0.95 and prefix caching disabled. The [manifest](manifest.json) pins the
  generation commit, weights, query data and sandbox.
- NL-to-symbolic translation and planning shared those same services. The
  client requested `min(4096, 8192 - prompt_tokens)` generated tokens. It
  recorded prompt length before rejecting prompts at or above 8,192 tokens
  locally. Thus `input_token_maxx` includes prompts that were never sent.
  The default runs have 56 records above 4,096 and five above 8,192; those
  five maxima represent rejected prompt attempts, not a larger server context.
- A short tail-phase observation measured 6.6–9.8 GiB PSS per active planner.
  Full-run peak memory and per-query process CPU time were not captured.

### Timing under the above configuration

| Per-query metric, P50 / P90 | Easy default | Easy Oracle | Human default | Human Oracle |
| --- | ---: | ---: | ---: | ---: |
| Search wall time (min) | 3.89 / 537.68 | 3.18 / 179.36 | 25.61 / 337.31 | 4.85 / 335.40 |
| Model-call wait during search (min) | 3.77 / 532.68 | 3.06 / 174.36 | 20.61 / 332.30 | 4.62 / 330.39 |
| Search wall time excluding recorded model wait (s) | 12.06 / 300.31 | 7.15 / 300.19 | 300.01 / 300.54 | 16.63 / 300.31 |

Planning search is timed after NL-to-symbolic translation. The recursive
search checks a 300-second budget after subtracting cumulative model-call
wait. This makes the recursive budget less sensitive to decoding speed and
service contention. Outer checks still use wall time after search branches
return, so slower inference or service contention can change which candidates
are explored and can affect pass rates. Local work is also sensitive to CPU
and scheduling. The archive records no termination reason, so it cannot
attribute individual failures to the outer cutoff. Subtracted time is
elapsed time, not CPU time or a hard end-to-end deadline. These timings are
descriptive for this configuration and do not rank the leaderboard.

## Recheck the archived results

Install the project dependencies and the Chinese sandbox from
[revision f03cc34](https://huggingface.co/datasets/LAMDA-NeSy/ChinaTravel-Sandbox/tree/f03cc343e84a74d4e3505d78fbacb5a54faff701).
Use the Query CSVs from
[revision a52ee09](https://huggingface.co/datasets/LAMDA-NeSy/ChinaTravel/tree/a52ee096296013f51292a6cb4dc46828f3ec438e).
From the repo root, run:

```bash
for run in easy-default easy-oracle human-default human-oracle; do
  python benchmarks/qwen3-8b-nesy-plan/recheck.py "$run" \
    --query-dir /path/to/pinned/ChinaTravel \
    --output-dir "artifacts/recheck/$run"
done
```

The command verifies the archived bytes, query CSV hash, installed Chinese
sandbox files and UID coverage,
restores per-UID JSON files, and runs the standard evaluator. It writes quality
CSVs, `efficiency_per_query.csv` and `efficiency_summary.csv`, and exits with an
error if the all-pass count differs from the manifest. The four JSONL
files contain all 908 result records. Rechecking does not require model
inference. Regenerating plans is a separate experiment and can produce
different outcomes under stochastic sampling.

Six human records contain bare `NaN` values in one train's `price` and `cost`
fields: lines 11, 27 and 59 of `human-default.jsonl`, and lines 11, 27 and 103
of `human-oracle.jsonl`. The sandbox has no fare for these train segments, and
the planner saved the missing values as `NaN`. Python's `json` module, which
the recheck uses, reads them, but strict JSON parsers reject these lines. A
missing value is not a valid price or cost, so all six records fail the schema
check. They also fail the commonsense and hard-logic checks.

## Regenerate plans with the archived inference policy

The generation code in the manifest identifies the agent revision. The
historical LLMNeSy entry point before the runtime refactor used an 8,192-token
context. The adapter in this directory reproduces the archived run's request policy
using the HTTP serving setup.

Use a separate Python 3.12 inference environment on a CUDA-compatible host.
[Install uv](https://docs.astral.sh/uv/getting-started/installation/) first,
then install the benchmark dependencies and the pinned backend:

```bash
python3.12 -m venv .venv-qwen3-bench
uv pip install --python .venv-qwen3-bench/bin/python -r requirements.txt \
  'vllm==0.8.5' 'torch==2.6.0' 'transformers==4.51.3' \
  'pyarrow==19.0.1' 'huggingface-hub==0.36.2'
export BENCHMARK_PYTHON="$PWD/.venv-qwen3-bench/bin/python"
```

Download the model weights at the revision pinned in the manifest:

```bash
.venv-qwen3-bench/bin/hf download Qwen/Qwen3-8B \
  --revision b968826d9c46dd6066d109eabc6255188de91218 \
  --local-dir chinatravel/local_llm/Qwen3-8B
```

Use the same query and sandbox revisions as the recheck above. Run one server
per GPU, for example:

```bash
bench=benchmarks/qwen3-8b-nesy-plan
model="$PWD/chinatravel/local_llm/Qwen3-8B"
bash "$bench/serve.sh" 3 18343 "$model"
```

The script launches vLLM 0.8.5 with one BF16 replica, an 8,192-token context,
0.95 GPU memory utilization, prefix caching disabled and vLLM generation
defaults. It uses the raw completions endpoint, with no server reasoning
parser or JSON schema decoding enabled. From another shell, from the repository root:

```bash
export BENCHMARK_PYTHON="$PWD/.venv-qwen3-bench/bin/python"
export CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 SETUPTOOLS_USE_DISTUTILS=local
export TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
bench=benchmarks/qwen3-8b-nesy-plan
model="$PWD/chinatravel/local_llm/Qwen3-8B"
"$BENCHMARK_PYTHON" "$bench/generate.py" \
  --query-dir /path/to/pinned/ChinaTravel \
  --model-dir "$model" --endpoint http://127.0.0.1:18343 \
  --output-dir artifacts/regenerate/qwen3-8b/easy \
  -- --splits easy --agent LLMNeSy --llm Qwen3-8B --lang zh --skip 1
```

Arguments after `--` are passed to `run_exp.py` under the benchmark adapter.
Add `--oracle_translation` there for Oracle, or select `--splits human` and
a separate output directory for human. For an individual query, add
`--index UID` after `--`. The generated results stay under the output
directory, separate from the frozen archive.

To reproduce the archived batching, use GPU IDs `(3 4 5)` for easy or
`(6 7)` for human on the original host, or equivalent available GPUs. Start
the server on port `18340 + GPU_ID` for each card. Run six workers per
variant per card, with nonoverlapping shards over the official CSV order.
For example, after starting the easy servers and exporting the worker
environment above:

```bash
gpus=(3 4 5)  # Use (6 7) for human and set split=human.
split=easy
query_dir=/path/to/pinned/ChinaTravel
out="$PWD/artifacts/regenerate/qwen3-8b/$split"
mkdir -p "$out/logs"
workers=()
for slot in "${!gpus[@]}"; do
  gpu="${gpus[$slot]}"
  for mode in default oracle; do
    flags=()
    if [[ "$mode" == oracle ]]; then flags+=(--oracle_translation); fi
    for ((worker=0; worker<6; worker++)); do
      shard=$((worker * ${#gpus[@]} + slot))
      CUDA_VISIBLE_DEVICES="" "$BENCHMARK_PYTHON" "$bench/generate.py" \
        --query-dir "$query_dir" --model-dir "$model" \
        --endpoint "http://127.0.0.1:$((18340 + gpu))" --output-dir "$out" \
        --shard "$shard" --shards "$((6 * ${#gpus[@]}))" \
        -- --splits "$split" --agent LLMNeSy --llm Qwen3-8B --lang zh --skip 1 "${flags[@]}" \
        >> "$out/logs/$mode-shard-$shard.log" 2>&1 &
      workers+=("$!")
    done
  done
done
status=0
for pid in "${workers[@]}"; do wait "$pid" || status=1; done
test "$status" -eq 0
```

Use a fresh output directory for an independent repeat. The adapter retries a
request up to three times, with increasing waits, after a timeout, a connection
error, HTTP 408, 429 or 5xx, or a response whose API body is truncated or
incomplete. Time lost to failed attempts does not count toward the planner's
search limit. If no attempt succeeds, or the server rejects the request with
another HTTP error, the worker logs the query UID and exits without saving a
result for it. Restore the server and rerun the same command. With `--skip 1`,
it keeps saved results, reuses cached translations and continues with the
remaining queries.

Isolated planner errors are saved with `"status": "skipped"`, and a resumed run
does not retry them. A valid completion with a wrong city or malformed generated
JSON is a model outcome and is not retried either. The archived Barcelona record
is one example and remains a scored failure.

The adapter renders the tokenizer's chat template with thinking enabled,
then uses raw completions for both translation and search. Sampling uses
temperature 0.6, top-p 0.95 and top-k 20. A locally accepted request receives
`min(4096, 8192 - prompt_tokens)` output tokens. Prompt lengths are recorded
before local rejection. The client removes the initial thinking block and
applies `json_repair` when JSON is requested. It sends no
`response_format=json_object` field. The repository's generic chat client
would ask the server for JSON mode, so plain `run_exp.py` with that client
does not reproduce the archived generation path. Omitting the generic
client's token limit and setting a server cap addresses length budgeting
only. The commands above use the archived client policy directly.

### Runtime measurements for new runs

NeSy workers write one JSON record per query attempt under the runtime log
directory's `telemetry/` subdirectory. Each record has a unique attempt ID.
Keep this directory with the run logs. `--skip 1` still depends on the plan
file, so a telemetry record from a server failure does not prevent a retry.

The records include end-to-end elapsed time, per-phase elapsed and process
CPU time, model call counts and duration, and the search stop reason. The
search phase starts before symbolic setup. At a search stop, the record also
gives the elapsed time on the existing budget clock and the model wait
credited by the planner. The requests made by `generate.py` supply HTTP
attempt counts and backoff time. Adapters that only expose logical calls
leave the underlying HTTP fields absent. Worker peak RSS is the Linux process
high-water mark since startup. It can carry over from earlier queries.

Start the resource sampler alongside the batch on Linux. Select the physical
GPU indices used for that batch and stop the sampler when the batch ends.

```bash
python benchmarks/qwen3-8b-nesy-plan/sample_resources.py \
  --gpus 0,1 --output artifacts/benchmark-run/hardware-samples.jsonl
```

Record the actual worker and server counts in the run configuration. Use the
sampled GPU memory and cgroup CPU counters in the hardware appendix. The CPU
counters are cumulative for the cgroup and GPU memory is sampled per device.
Neither measurement is attributed to individual queries.
