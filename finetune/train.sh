#!/usr/bin/env bash
# Train the LoRA adapter (see docs/adr/0003). Run from anywhere; needs a Mac with Apple silicon.
#
#   finetune/train.sh                 # first try: 360 iterations (about 3 epochs)
#   ITERS=120 finetune/train.sh       # quick smoke test
#
# Continue an earlier run into a NEW folder (step numbers restart at 1, so iteration 40 of
# the continued run is 40 steps after the one you resumed from):
#   ADAPTERS=finetune/adapters-400 RESUME=finetune/adapters-200/adapters.safetensors \
#     ITERS=200 finetune/train.sh
#
# Writes $ADAPTERS (default finetune/adapters/; a checkpoint every 40 iterations, plus adapters.safetensors
# for the last one). Watch "Val loss": pick the checkpoint where it is lowest, not
# necessarily the last. If a flag is rejected, compare with `mlx_lm.lora --help`.
set -euo pipefail
cd "$(dirname "$0")/.."

MODEL="${MODEL:-mlx-community/Meta-Llama-3.1-8B-Instruct-4bit}"
ITERS="${ITERS:-360}"
ADAPTERS="${ADAPTERS:-finetune/adapters}"
RESUME_ARGS=()
[ -n "${RESUME:-}" ] && RESUME_ARGS=(--resume-adapter-file "$RESUME")

uv run python -m finetune.prepare_data

uv run --python 3.12 --no-project --with "mlx-lm[train]" mlx_lm.lora \
  --model "$MODEL" \
  --train \
  --data finetune/data \
  --adapter-path "$ADAPTERS" \
  ${RESUME_ARGS[@]+"${RESUME_ARGS[@]}"} \
  --iters "$ITERS" \
  --batch-size 4 \
  --num-layers 16 \
  --learning-rate 5e-5 \
  --steps-per-report 10 \
  --steps-per-eval 40 \
  --save-every 40 \
  --val-batches 25 \
  --max-seq-length 2048 \
  --mask-prompt \
  --grad-checkpoint \
  --seed 0
