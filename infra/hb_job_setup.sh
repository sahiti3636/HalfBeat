#!/bin/bash
# Installs vLLM and starts the pinned model. Run on the GPU machine.
set -e
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
[ -d ~/v ] || uv venv -q -p 3.12 ~/v
uv pip install -q -p ~/v/bin/python vllm==0.36.0 aiohttp
nohup ~/v/bin/vllm serve Qwen/Qwen2.5-1.5B-Instruct --revision 989aa7980e4cf806f80c7fef2b1adb7bc71aa306 \
  --served-model-name qwen --host 127.0.0.1 --port 8000 --dtype bfloat16 --max-model-len 8192 \
  --gpu-memory-utilization 0.85 > ~/vllm.log 2>&1 &
for i in $(seq 120); do curl -sf http://127.0.0.1:8000/health >/dev/null && echo READY && exit 0; sleep 5; done
echo "NOT READY"; tail -30 ~/vllm.log; exit 1
