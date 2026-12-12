# Architecture Decision Records

| ADR | Topic | Status |
| --- | --- | --- |
| [0001](0001-journal-extraction-prompt-optimization.md) | Journal extraction and prompt optimization (carried over from homework) | Mostly decided; a few parameters open |
| [0002](0002-text-to-sql-evaluation.md) | Text-to-SQL evaluation for "Ask Llama" | Metric and seed questions decided; dataset generation next |

## Open decisions (not yet made)

- **UI framework and form:** desktop (PySide6, Tkinter, Kivy considered) versus a local web app.
- **Database:** SQLite is the working assumption (the schema is SQLite); PostgreSQL and DuckDB were considered.
- **How "Ask Llama" touches the database:** working assumption is model-written SQL behind a read-only connection and validation (see ADR 0002). Fixed query tools and a structured query spec were the alternatives.
- **Model serving:** Ollama versus a llama.cpp or MLX-LM server started by the app.
- **Quantization route:** transformers with optimum-quanto versus Ollama with GGUF.
- **Fine-tuning:** whether to fine-tune the 8B for text-to-SQL, decided after the baseline measurement in ADR 0002.
- **Clarification behavior:** whether the extraction step asks the user instead of guessing on vague input ("a few episodes", "the weekend").
- **Test strategy for the UI:** pytest-qt versus other end-to-end options.
- **Inference pipeline documentation:** a rubric item for the final project; design and sampling settings per task still to be written.
