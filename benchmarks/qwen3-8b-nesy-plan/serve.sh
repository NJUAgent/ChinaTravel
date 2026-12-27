#!/usr/bin/env bash
# Usage: serve.sh GPU PORT /path/to/Qwen3-8B
set -euo pipefail
gpu="${1:?GPU index required}"
port="${2:?port required}"
model="${3:?local Qwen3-8B directory required}"
python="${BENCHMARK_PYTHON:-python}"
export CUDA_VISIBLE_DEVICES="$gpu" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 SETUPTOOLS_USE_DISTUTILS=local
export TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1 VLLM_NO_USAGE_STATS=1
exec "$python" -m vllm.entrypoints.openai.api_server \
    --host 127.0.0.1 --port "$port" --model "$model" --served-model-name Qwen3-8B \
    --dtype bfloat16 --tensor-parallel-size 1 --max-model-len 8192 \
    --gpu-memory-utilization 0.95 --no-enable-prefix-caching \
    --generation-config vllm --disable-log-requests
