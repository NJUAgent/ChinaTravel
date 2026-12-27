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
| Schema pass rate | 89.00% | 88.00% | 81.17% | 78.57% |
| Commonsense micro / macro | 89.00% / 89.00% | 88.00% / 88.00% | 81.05% / 79.22% | 78.50% / 76.62% |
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
[revision 2a59328](https://huggingface.co/datasets/LAMDA-NeSy/ChinaTravel-Sandbox/tree/2a59328eccab17df86e5201f2d238ddede7f2b5f).
Use the Query CSVs from
[revision fb8e7dc](https://huggingface.co/datasets/LAMDA-NeSy/ChinaTravel/tree/fb8e7dc906a3eaa6d6676ae91d9c5f208028ca9d).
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
