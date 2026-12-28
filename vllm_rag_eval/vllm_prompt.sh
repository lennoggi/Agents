#!/bin/bash
set -euo pipefail

# This command assumes a vLLM server is up and running at http://localhost:8000.
# Check out http://localhost:8000/docs (FastAPI endpoint) for the full list of
# available endpoints.
curl http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "/home/nlennoggi210076/.cache/huggingface/hub/models--Qwen--Qwen3-0.6B/snapshots/c1899de289a04d12100db370d81485cdf75e47ca",
    "messages": [
      {"role": "system", "content": "Please write your answer in Markdown format."},
      {"role": "user", "content": "Can you help me get started with VTK?"}
    ]
   }'
##    ],
##    "max_tokens": 128,
##    "temperature": 0.7
##  }'

