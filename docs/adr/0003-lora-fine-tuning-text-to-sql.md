# ADR 0003: LoRA fine-tuning for text-to-SQL

Status: accepted 2026-12-12 (author's go-ahead on the approach); first training run pending.

## Context

Measured on the held-out sets (ADR 0002, `docs/finetuning.md`), the un-tuned Llama 3.1 8B (4-bit) with the best prompt so far (v2) scores about 30% strict accuracy. The goal is 75%. The failures are in choosing the right filter, grouping, and result shape (comparisons 0/46, counting sessions 8/60, never `UNANSWERABLE`), and adding prompt examples fixes one pattern while the model copies it into others. The training set (`eval/datasets/train.jsonl`, 484 pairs) and the held-out tests already exist.

## Decisions

| Topic | Decision | Why |
|---|---|---|
| Method | LoRA adapters on the model's attention layers (MLX-LM `mlx_lm.lora`) | Runs on the Mac (Apple silicon, 32 GB) with no cloud account. Trains a small adapter, not all 8B weights. |
| Base model | `mlx-community/Meta-Llama-3.1-8B-Instruct-4bit` (so training is QLoRA) | Same model family and instruct tuning as the app's current model. 4-bit weights leave plenty of memory for training. The deployed model is also 4-bit, so training sees similar quantization noise. |
| What is trained | The SQL only: prompt tokens are masked from the loss (`--mask-prompt`) | The prompt is the same long boilerplate every time. Without masking, the loss would reward memorizing it. |
| Prompt format | The `baseline-v1` prompt (schema, short rules, question), no few-shot examples. "Today is" is set to a random date per example. | The tuned model should learn the patterns, not rely on examples. Reusing `baseline-v1` also makes "base model vs tuned model, same prompt" a clean comparison. The SQL uses `'now'`, so the model must ignore the date in the prompt, and varying it teaches that. |
| Training data | `eval/datasets/train.jsonl` (484 questions, 242 instances, 22 query types). Validation: `validation.jsonl` (88). | Both test sets stay untouched until the final measurement. |
| Hyperparameters (first try) | LoRA defaults for rank and scale, 16 layers, batch size 4, about 3 epochs (360 iterations), learning rate 5e-5, validation every 40 iterations with a checkpoint saved each time | Conservative starting point for a few hundred examples. The best checkpoint is chosen by validation loss, not by the final iteration. |
| Deployment | Fuse the adapter into the model (de-quantized to bf16), convert it with llama.cpp (`convert_hf_to_gguf.py`, then `llama-quantize` to `Q4_K_M`, the same level as the current model), and import the GGUF into Ollama. Ollama's own `--quantize` was tried first and only offers `int4`/`int8`/`nvfp4`/`mxfp4`/`mxfp8`, not `Q4_K_M`. | The app already talks to Ollama, so it needs no new serving code. Quantizing to the same `q4_K_M` as the baseline keeps the comparison fair and the memory use the same. |
| Chat template | The Ollama Modelfile uses a `TEMPLATE` that matches what training rendered, including Llama 3.1's default system header | Training renders prompts through the Hugging Face chat template, while Ollama's stock Llama 3.1 template differs slightly. A mismatch quietly lowers accuracy. `finetune/check_template.py` prints the training text for comparison. |
| Success criteria | Strict accuracy on `test_in_distribution` (88) and `test_unseen_types` (150), against the goals in `docs/finetuning.md` (75% minimum). The seed set (42) is reported for reference. | Set before the first result, so the number cannot move the goalposts. |

## Alternatives considered

- **Hugging Face transformers with PEFT on Apple's MPS backend:** more portable, but slower and less reliable on Mac than MLX, and 4-bit training (bitsandbytes) does not run on Mac.
- **Unsloth or a cloud GPU:** faster, but needs a CUDA machine or a paid account, and the result still has to be converted for Ollama.
- **LoRA on the bf16 base (no quantization):** slightly cleaner weights to fuse, but about 16 GB for the model alone, which leaves little room on 32 GB. Revisit if the 4-bit run quantizes poorly.
- **Full fine-tuning:** too much memory, and a small dataset would overfit.
- **A system message plus a user message for the prompt:** would work, but the current runner and the app send one user message. Keeping one message avoids changing them.

## Risks and how we check them

- **Overfitting the 22 query types.** The unseen-type test measures this. If in-distribution is high and unseen-type stays low, the model has memorized patterns, and more variety is needed in the data, not more training.
- **Template mismatch** (above). Check the rendered training text against the Modelfile template before trusting any score.
- **Quantization loss.** Compare the fused model's quality before and after the `q4_K_M` step if the final score is lower than the validation loss suggests.
- **The dataset is synthetic.** The wordings are patterns, more regular than real questions. The 42 hand-written seed questions are the check on real phrasing, so a tuned model that wins on the generated tests but not on the seeds is a warning sign.
- **No rollback needed in the app yet.** The tuned model is a separate Ollama model name, so the baseline stays installed.

## Procedure

Scripts and commands are in `finetune/` and summarized in `docs/finetuning.md`:

1. `uv run python -m finetune.prepare_data` writes `finetune/data/train.jsonl` and `valid.jsonl`.
2. `finetune/train.sh` runs `mlx_lm.lora`.
3. `finetune/fuse_and_import.sh <checkpoint>` fuses, imports, and quantizes.
4. `uv run python -m eval.run_baseline --model japanese-sql --prompt-version baseline-v1 --dataset ... --label ...` measures it.

## Result

The 400-iteration model (`japanese-sql-400`) scored 85.2% on the in-distribution test (goal 75%) and 42.0% on query types it never trained on. Details: `docs/finetuning.md`. No more training was done.

## Use in the app (2026-12-14)

"Ask Llama" has an "Answer with" dropdown, remembered in `data/settings.json`:

- **Fixed tools** (default): the original flow, where the model picks one of six query tools.
- **SQL model (tuned)**: `src/text_to_sql.py` sends the question to `japanese-sql-400` with the same `baseline-v1` prompt it was trained on, then runs the reply under the ADR 0002 guardrails (single SELECT, read-only connection, `immersion_event` only, 200-row limit, 5 s timeout). `'now'` is pinned to the user's local date, because SQLite's own `'now'` is UTC.

The answer is written out as text, not a table: one value as "Result: 165 minutes", a list as numbered lines ("1. novel - 90 minutes"), and the SQL is under "See how". Units (minutes, hours, days) are added only when the column name makes them clear, and long lists are cut at 25 lines with a count of the rest. This is formatting only; every number comes straight from the query. `UNANSWERABLE` shows a plain explanation. A blocked or failing query, a missing Ollama model, or an unreachable Ollama shows "Sorry, I couldn't answer that: ..." and never changes data. The model name is the `TUNED_MODEL` constant in `src/text_to_sql.py`.

The unseen-type result matters here: for question shapes it was not trained on, such as year-vs-year comparisons or average per active day, it often returns a wrong number that looks plausible. The SQL under "See how" is there so the answer can be checked.

## Still open

- Learning rate, rank, and number of epochs, tuned using validation loss only.
- Whether to also train on the 42 hand-written seed questions for the final model (they would then no longer be a clean test).
