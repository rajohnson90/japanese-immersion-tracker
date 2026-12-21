"""Runs the homework 10 MIPROv2-optimized extraction prompt against the
local Ollama model to turn a journal entry into structured immersion
entries (Decisions 8 and 15 in the homework 11 ADR). The optimized
instructions are loaded from data/optimized_journal_extractor.json,
produced by src/prompt_optimization.py in homework 10 (its demos list
is empty - see "(no few-shot demos)" in docs/inference-pipeline.md).
"""

from datetime import datetime
from pathlib import Path

from src.extraction_schema import clean_time_of_day, has_time_of_day_cue
from src.prompt_optimization import (
    JournalExtractor,
    ensure_ollama_lm_configured,
    parse_predicted_json,
)

OPTIMIZED_PROGRAM_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "optimized_journal_extractor.json"
)

_module = None


def _get_module():
    global _module
    if _module is None:
        ensure_ollama_lm_configured()
        _module = JournalExtractor()
        _module.load(str(OPTIMIZED_PROGRAM_PATH))
    return _module


def extract_journal_entries(entry_text: str, today: str | None = None) -> list[dict]:
    today = today or datetime.now().astimezone().date().isoformat()
    module = _get_module()
    prediction = module(today=today, entry=entry_text)
    entries, valid_json = parse_predicted_json(prediction.entries_json)
    if not valid_json:
        return []
    stated = has_time_of_day_cue(entry_text)
    for entry in entries:
        # Always present, and always a valid bucket or None, so the rest of
        # the app never sees a made-up value. Without a time cue in the
        # entry the model's answer is dropped (see extraction_schema.py).
        entry["time_of_day"] = (
            clean_time_of_day(entry.get("time_of_day")) if stated else None
        )
    return entries
