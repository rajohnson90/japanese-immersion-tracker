#!/usr/bin/env bash
# Fuse a trained adapter into the model and load it into Ollama (see docs/adr/0003).
#
#   finetune/fuse_and_import.sh              # use the final adapters.safetensors
#   finetune/fuse_and_import.sh 200          # use the checkpoint saved at iteration 200
#   NAME=japanese-sql finetune/fuse_and_import.sh
#
# 1. mlx_lm.fuse merges the adapter into the 4-bit base and de-quantizes it to bf16.
# 2. `ollama create` imports that and quantizes it to q4_K_M, the same level as the
#    llama3.1:8b-instruct-q4_K_M model used for the baseline.
# If your Ollama has no --quantize flag, convert with llama.cpp instead (see
# docs/finetuning.md, "If ollama create cannot quantize").
set -euo pipefail
cd "$(dirname "$0")/.."

MODEL="${MODEL:-mlx-community/Meta-Llama-3.1-8B-Instruct-4bit}"
NAME="${NAME:-japanese-sql}"
ADAPTERS=finetune/adapters

if [ $# -ge 1 ]; then
  checkpoint=$(printf "%s/%07d_adapters.safetensors" "$ADAPTERS" "$1")
  [ -f "$checkpoint" ] || { echo "no such checkpoint: $checkpoint" >&2; exit 1; }
  [ -f "$ADAPTERS/final_adapters.safetensors" ] || cp "$ADAPTERS/adapters.safetensors" "$ADAPTERS/final_adapters.safetensors"
  cp "$checkpoint" "$ADAPTERS/adapters.safetensors"
  echo "using checkpoint from iteration $1"
fi

rm -rf finetune/fused
uv run --python 3.12 --no-project --with "mlx-lm[train]" mlx_lm.fuse \
  --model "$MODEL" \
  --adapter-path "$ADAPTERS" \
  --save-path finetune/fused \
  --de-quantize

ollama create "$NAME" -f finetune/Modelfile --quantize q4_K_M
echo "created Ollama model '$NAME'. Measure it with:"
echo "  uv run python -m eval.run_baseline --model $NAME --prompt-version baseline-v1 --label tuned-seed"
