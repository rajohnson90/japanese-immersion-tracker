#!/usr/bin/env bash
# Fuse a trained adapter, convert it to a q4_K_M GGUF, and load it into Ollama (ADR 0003).
#
#   finetune/fuse_and_import.sh              # use the final adapters.safetensors
#   finetune/fuse_and_import.sh 200          # use the checkpoint saved at iteration 200
#   NAME=japanese-sql SKIP_FUSE=1 finetune/fuse_and_import.sh   # reuse finetune/fused
#   NAME=japanese-sql-400 ADAPTERS=finetune/adapters-400 finetune/fuse_and_import.sh
#
# 1. mlx_lm.fuse merges the adapter into the 4-bit base and de-quantizes it to bf16.
# 2. llama.cpp converts that to a GGUF file and quantizes it to Q4_K_M, the same
#    level as the llama3.1:8b-instruct-q4_K_M model used for the baseline.
#    (Ollama's own --quantize cannot produce Q4_K_M, only int4/int8.)
# 3. `ollama create` loads the GGUF with the template from finetune/Modelfile.
#
# Needs about 40 GB of free disk while it runs (bf16 model, f16 GGUF, Q4 GGUF).
# Needs cmake only if llama-quantize is not installed (`brew install llama.cpp` or `brew install cmake`).
set -euo pipefail
cd "$(dirname "$0")/.."

MODEL="${MODEL:-mlx-community/Meta-Llama-3.1-8B-Instruct-4bit}"
NAME="${NAME:-japanese-sql}"
ADAPTERS="${ADAPTERS:-finetune/adapters}"
LLAMA=finetune/llama.cpp
GGUF=finetune/gguf

if [ $# -ge 1 ]; then
  checkpoint=$(printf "%s/%07d_adapters.safetensors" "$ADAPTERS" "$1")
  [ -f "$checkpoint" ] || { echo "no such checkpoint: $checkpoint" >&2; exit 1; }
  [ -f "$ADAPTERS/final_adapters.safetensors" ] || cp "$ADAPTERS/adapters.safetensors" "$ADAPTERS/final_adapters.safetensors"
  cp "$checkpoint" "$ADAPTERS/adapters.safetensors"
  echo "using checkpoint from iteration $1"
fi

if [ "${SKIP_FUSE:-0}" != "1" ]; then
  rm -rf finetune/fused
  uv run --python 3.12 --no-project --with "mlx-lm[train]" mlx_lm.fuse \
    --model "$MODEL" \
    --adapter-path "$ADAPTERS" \
    --save-path finetune/fused \
    --dequantize
fi

# llama.cpp: conversion script from the repository, quantizer from PATH or a local build.
[ -d "$LLAMA" ] || git clone --depth 1 https://github.com/ggml-org/llama.cpp "$LLAMA"
if command -v llama-quantize >/dev/null 2>&1; then
  QUANTIZE=llama-quantize
else
  command -v cmake >/dev/null 2>&1 || { echo "need cmake: brew install cmake  (or: brew install llama.cpp)" >&2; exit 1; }
  [ -x "$LLAMA/build/bin/llama-quantize" ] || {
    cmake -S "$LLAMA" -B "$LLAMA/build" -DCMAKE_BUILD_TYPE=Release
    cmake --build "$LLAMA/build" --target llama-quantize -j
  }
  QUANTIZE="$LLAMA/build/bin/llama-quantize"
fi

mkdir -p "$GGUF"
uv run --python 3.12 --no-project \
  --with torch --with numpy --with sentencepiece --with transformers \
  --with safetensors --with protobuf --with gguf \
  python "$LLAMA/convert_hf_to_gguf.py" finetune/fused \
  --outfile "$GGUF/model-f16.gguf" --outtype f16
"$QUANTIZE" "$GGUF/model-f16.gguf" "$GGUF/model-q4_K_M.gguf" Q4_K_M
rm -f "$GGUF/model-f16.gguf"

# Same Modelfile, but pointing at the GGUF.
sed 's#^FROM .*#FROM ./model-q4_K_M.gguf#' finetune/Modelfile > "$GGUF/Modelfile"
ollama create "$NAME" -f "$GGUF/Modelfile"
echo "created Ollama model '$NAME'. Measure it with:"
echo "  uv run python -m eval.run_baseline --model $NAME --prompt-version baseline-v1 --label tuned-seed"
