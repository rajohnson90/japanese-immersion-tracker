# Architecture Decision Records

| ADR | Topic | Status |
| --- | --- | --- |
| [0001](0001-journal-extraction-prompt-optimization.md) | Journal extraction and prompt optimization (carried over from homework) | Decided |
| [0002](0002-text-to-sql-evaluation.md) | Text-to-SQL evaluation for "Ask Llama" | Decided and implemented: metric, seed questions, gold SQL, generated dataset |
| [0003](0003-lora-fine-tuning-text-to-sql.md) | LoRA fine-tuning for text-to-SQL (MLX-LM, Ollama deployment) | Accepted and done: 85.2% in-distribution, 42.0% unseen types; in the app as an Ask Llama mode |

## Decided in practice (no separate ADR)

- **UI framework and form:** a desktop app with PySide6 (copied from the homework).
- **Database:** SQLite (`data/journal.db`).
- **How "Ask Llama" touches the database:** both ways exist, chosen by a dropdown. Fixed query tools are the original; model-written SQL behind a read-only connection and validation is the second (ADR 0002 and 0003).
- **Model serving:** Ollama, started by the app if it is not running.
- **Quantization route:** GGUF Q4_K_M through llama.cpp, imported into Ollama (ADR 0003).
- **Fine-tuning:** LoRA with MLX-LM (ADR 0003).
- **Test strategy for the UI:** pytest-qt.
- **Clarification behavior:** extraction never asks the user to clarify vague input. It leaves unstated fields null, and the validation window is the place to correct them (ADR 0001).

- **Inference pipeline documentation:** written in [`docs/inference-pipeline.md`](../inference-pipeline.md) (design, sampling settings, and failure handling for each pipeline).

## Open decisions (not yet made)

None.
