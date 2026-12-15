"""Measure how long each Ask Llama / extraction call takes, end to end.

    uv run python -m scripts.measure_latency --runs 10

Needs Ollama running with the base model (llama3.1:8b-instruct-q4_K_M) and
the tuned SQL model (japanese-sql-400) available. For each pipeline it times
`runs` different inputs, one after another, with DSPy's response cache off so
every call really reaches the model:

- extraction: journal entry in, cleaned records out (src/extraction.py)
- tools:      question in, tool call out (the model call only)
- sql:        question in, rows out, including the safety checks and the query

The first call to a model includes loading it into memory, so it is reported
separately as "first call"; the median and slowest are over the remaining
(warm) calls. Close other heavy programs while it runs.
"""

import argparse
import json
import statistics
import tempfile
import time
from datetime import date
from pathlib import Path

import dspy

from eval import config, generator
from eval.tool_questions import QUESTIONS
from src import ask_llama, extraction
from src import prompt_optimization as po
from src import text_to_sql

ROOT = Path(__file__).resolve().parent.parent


def summarize(seconds: list[float]) -> dict:
    """First call, then median / mean / fastest / slowest over the rest."""
    warm = seconds[1:] or seconds
    return {
        "calls": len(seconds),
        "first_call": seconds[0],
        "median": statistics.median(warm),
        "mean": statistics.mean(warm),
        "fastest": min(warm),
        "slowest": max(warm),
    }


def timed(function, inputs) -> list[float]:
    seconds = []
    for item in inputs:
        started = time.perf_counter()
        function(item)
        seconds.append(time.perf_counter() - started)
        print(f"  {seconds[-1]:6.2f} s", flush=True)
    return seconds


def spread(items, count):
    """`count` items spread evenly over the list, so the sample is not all
    the same tool or the same kind of entry."""
    step = max(1, len(items) // count)
    return list(items)[::step][:count]


def measure_extraction(runs: int) -> list[float]:
    cases = json.loads((ROOT / "data" / "journal_dataset.json").read_text())
    test = [c for c in cases if c["split"] == "test"]
    entries = [c["entry"] for c in spread(test, runs)]
    return timed(lambda text: extraction.extract_journal_entries(text, today="2026-12-14"), entries)


def measure_tools(runs: int) -> list[float]:
    selector = ask_llama.AskLlamaToolSelector()
    questions = [q[2] for q in spread(QUESTIONS, runs)]
    return timed(
        lambda question: selector(today=config.PINNED_TODAY.isoformat(), question=question),
        questions,
    )


def measure_sql(runs: int) -> list[float]:
    path = config.DATASET_DIR / "test_in_distribution.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines() if line]
    questions = [r["question"] for r in spread(records, runs)]
    with tempfile.TemporaryDirectory() as directory:
        db_path = Path(directory) / "seed.db"
        generator.build_database(config.SEEDS[0], db_path)

        def run(question):
            try:
                text_to_sql.ask_sql(question, date(2026, 12, 16), db_path=db_path)
            except text_to_sql.TextToSqlError as error:
                # A blocked or failing query still took model time; count it.
                print(f"    (query not answered: {error})")

        return timed(run, questions)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--runs", type=int, default=10, help="inputs per pipeline")
    parser.add_argument("--out", help="also write the results to this JSON file")
    args = parser.parse_args()

    lm = dspy.LM(
        f"openai/{po.OLLAMA_MODEL}",
        api_base=po.OLLAMA_API_BASE,
        api_key="ollama",
        temperature=po.OLLAMA_TEMPERATURE,
        max_tokens=po.OLLAMA_MAX_TOKENS,
        timeout=po.OLLAMA_TIMEOUT_SECONDS,
        cache=False,
    )

    # Configure DSPy once here, as the app does at startup, then override the
    # model below with a copy that has the response cache off.
    po.ensure_ollama_lm_configured()

    results = {}
    with dspy.context(lm=lm, adapter=dspy.ChatAdapter()):
        for name, function in (
            ("extraction", measure_extraction),
            ("tools", measure_tools),
            ("sql", measure_sql),
        ):
            print(f"\n{name} ({args.runs} calls)")
            try:
                results[name] = summarize(function(args.runs))
            except Exception as error:  # noqa: BLE001 - report and keep going
                print(f"  skipped: {type(error).__name__}: {error}")

    print("\n| Pipeline | First call | Median | Mean | Fastest | Slowest |")
    print("|---|---|---|---|---|---|")
    for name, s in results.items():
        print(
            f"| {name} | {s['first_call']:.1f} s | {s['median']:.1f} s | "
            f"{s['mean']:.1f} s | {s['fastest']:.1f} s | {s['slowest']:.1f} s |"
        )
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
