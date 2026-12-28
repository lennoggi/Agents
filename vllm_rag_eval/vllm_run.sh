#! /bin/bash
set -euox pipefail

MODEL_PATH="/home/nlennoggi210076/.cache/huggingface/hub/models--Qwen--Qwen3-0.6B/snapshots/c1899de289a04d12100db370d81485cdf75e47ca"

# Needed to avoid vLLM server crashes at inference time due to `libsleef` not
# being found
export LD_LIBRARY_PATH="$(realpath vllm_rag_eval_venv/lib/python3.12/site-packages/triton/_C)${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

vllm serve "${MODEL_PATH}" \
  --max-model-len 8192 \
  --kv-cache-memory-bytes 8589934592 \
  --enforce-eager
