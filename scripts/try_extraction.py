"""Try the extraction prompt on one or more journal entries and print what
the model returned before and after the app's cleanup, so a missing field
can be traced to the model or to the code.

    uv run python -m scripts.try_extraction "Watched 30 minutes of anime tonight."
    uv run python -m scripts.try_extraction "entry one" "entry two"

Needs Ollama running with the extraction model pulled.
"""

import json
import sys

from src import extraction
from src.prompt_optimization import parse_predicted_json


def main(texts: list[str]) -> None:
    module = extraction._get_module()
    today = "2026-12-14"
    for text in texts:
        prediction = module(today=today, entry=text)
        raw = prediction.entries_json
        records, valid = parse_predicted_json(raw)
        print(f"\nentry:    {text}")
        print(f"raw JSON: {raw}")
        print(f"valid:    {valid}")
        cleaned = extraction.extract_journal_entries(text, today=today)
        print("after cleanup (what the app sees):")
        print(json.dumps(cleaned, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
