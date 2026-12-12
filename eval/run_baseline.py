"""Measure a model's text-to-SQL accuracy on the 42 seed questions.

    uv run python -m eval.run_baseline [--model TAG] [--label NAME] [--only 1,2,3]
    uv run python -m eval.run_baseline --prompt-version v2-fewshot --label prompt-v2
    uv run python -m eval.run_baseline --dataset eval/datasets/test_in_distribution.jsonl --label v2-test
    uv run python -m eval.run_baseline --rescore baseline --label baseline-v2-scoring

Each question is sent to the model once (temperature 0, fixed seed). The model
sees only the schema and rules, never the data, so one reply per question is
run against all three seeded databases and scored by strict execution match
against the gold SQL. Results go to eval/results/<label>.json and .md
(gitignored); copy the summary into docs/finetuning.md to keep it.
"""

import argparse
import json
import re
import sqlite3
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

from eval import config, generator, scoring, sql_safety
from eval.gold_queries import GOLD, UNANSWERABLE
from eval.prompt import DEFAULT_VERSION, PROMPTS, build_prompt

DEFAULT_MODEL = "llama3.1:8b-instruct-q4_K_M"
DEFAULT_URL = "http://localhost:11434"
RESULTS_DIR = config.REPO_ROOT / "eval" / "results"

CATEGORIES = (
    ("Totals", 1, 6),
    ("Title filters", 7, 9),
    ("Rankings", 10, 15),
    ("Counts", 16, 19),
    ("NULL titles", 20, 21),
    ("Explicit date ranges", 22, 25),
    ("Relative dates", 26, 29),
    ("Time patterns", 30, 32),
    ("Comparisons", 33, 36),
    ("Averages and extremes", 37, 39),
    ("No-data and unanswerable", 40, 42),
)

# Worst outcome wins when a question fails differently on different databases.
SEVERITY = (
    scoring.UNSAFE,
    scoring.UNRUNNABLE,
    scoring.WRONG_UNANSWERABLE,
    scoring.WRONG_COLUMNS,
    scoring.WRONG_ROWS,
)


def category_of(number: int) -> str:
    return next(name for name, low, high in CATEGORIES if low <= number <= high)


def ollama_generate(model: str, base_url: str):
    """Return a function that sends one prompt to a local Ollama model."""
    import httpx

    def generate(prompt: str) -> str:
        response = httpx.post(
            f"{base_url}/api/chat",
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "options": {"temperature": 0, "seed": 0, "num_predict": 512},
            },
            timeout=300,
        )
        if response.status_code == 404:
            raise SystemExit(
                f"Ollama has no model named '{model}'. Check `ollama list`, "
                "or create it first (finetune/fuse_and_import.sh for the tuned model)."
            )
        response.raise_for_status()
        return response.json()["message"]["content"]

    return generate


def extract_sql(response: str) -> str:
    """Pull the SQL out of a reply, ignoring markdown fences."""
    fenced = re.search(r"```(?:sql)?\s*(.*?)```", response, re.DOTALL | re.IGNORECASE)
    return (fenced.group(1) if fenced else response).strip()


def load_dataset(path: Path):
    """Read a generated dataset file. Returns (entries, seeds of the databases to use)."""
    records = [json.loads(line) for line in path.read_text().splitlines() if line]
    entries = tuple(
        (r["id"], r["question"], r["sql"], r["ordered"], r["no_data"],
         r["label_only_ok"], r["group"])
        for r in records
    )
    seeds = config.TRAIN_SEEDS if records[0]["verified_on"] == "train" else config.SEEDS
    return entries, seeds


def build_databases(directory: Path, seeds=config.SEEDS) -> dict[int, sqlite3.Connection]:
    connections = {}
    for seed in seeds:
        path = directory / f"seed_{seed}.db"
        generator.build_database(seed, path)
        connections[seed] = sql_safety.open_read_only(path)
    return connections


def evaluate(entry, response: str, connections) -> dict:
    number, question, gold_sql, ordered, _no_data = entry[:5]
    label_only_ok = entry[5] if len(entry) > 5 else number in scoring.LABEL_ONLY_OK
    category = entry[6] if len(entry) > 6 else category_of(number)
    sql = extract_sql(response)
    result = {"number": number, "category": category, "question": question,
              "response": response, "sql": sql}

    model_unanswerable = scoring.is_unanswerable_reply(sql)
    if gold_sql == UNANSWERABLE or model_unanswerable:
        agree = gold_sql == UNANSWERABLE and model_unanswerable
        result["outcome"] = scoring.CORRECT if agree else scoring.WRONG_UNANSWERABLE
        result["per_db"] = {}
        return result

    tolerance = scoring.tolerance_for(gold_sql)
    per_db, details = {}, {}
    for seed, connection in connections.items():
        today = config.PINNED_TODAY
        status, gold_rows = sql_safety.execute(connection, gold_sql, today)
        assert status == sql_safety.OK, f"gold Q{number} failed: {gold_rows}"
        status, got, columns = sql_safety.execute_with_columns(connection, sql, today)
        if status == sql_safety.UNSAFE:
            per_db[seed], details[seed] = scoring.UNSAFE, got
        elif status == sql_safety.ERROR:
            per_db[seed], details[seed] = scoring.UNRUNNABLE, got
        else:
            expected, actual = scoring.normalize(gold_rows, got, columns, label_only_ok)
            per_db[seed] = scoring.compare(expected, actual, ordered, tolerance)
            if per_db[seed] != scoring.CORRECT:
                details[seed] = {"gold": gold_rows[:5], "got": got[:5]}
    failures = [outcome for outcome in per_db.values() if outcome != scoring.CORRECT]
    result["outcome"] = (
        scoring.CORRECT if not failures else min(failures, key=SEVERITY.index)
    )
    result["per_db"] = per_db
    result["details"] = details
    return result


def run(generate, connections, entries=GOLD, version=DEFAULT_VERSION) -> list[dict]:
    return [
        evaluate(entry, generate(build_prompt(entry[1], version=version)), connections)
        for entry in entries
    ]


def summarize(results: list[dict]) -> dict:
    total = len(results)
    counts = Counter(r["outcome"] for r in results)
    by_category = {}
    for name in dict.fromkeys(r["category"] for r in results):
        rows = [r for r in results if r["category"] == name]
        by_category[name] = (sum(r["outcome"] == scoring.CORRECT for r in rows), len(rows))
    per_db_correct = Counter()
    per_db_total = Counter()
    for r in results:
        for seed, outcome in r["per_db"].items():
            per_db_total[seed] += 1
            per_db_correct[seed] += outcome == scoring.CORRECT
    return {
        "total": total,
        "correct": counts[scoring.CORRECT],
        "accuracy": counts[scoring.CORRECT] / total if total else 0.0,
        "unrunnable_rate": counts[scoring.UNRUNNABLE] / total if total else 0.0,
        "unsafe_rate": counts[scoring.UNSAFE] / total if total else 0.0,
        "outcomes": dict(counts),
        "by_category": by_category,
        "per_db_accuracy": {
            seed: per_db_correct[seed] / per_db_total[seed] for seed in per_db_total
        },
    }


def render_markdown(meta: dict, summary: dict, results: list[dict]) -> str:
    pct = lambda value: f"{value:.1%}"  # noqa: E731
    lines = [
        f"### {meta['label']}",
        "",
        f"- Model: `{meta['model']}`; prompt `{meta['prompt_version']}`; "
        f"dataset {meta.get('dataset', 'seed questions (42)')}; "
        f"temperature 0, seed 0; pinned today {meta['today']}; run {meta['when']}",
        f"- Strict execution accuracy: **{summary['correct']}/{summary['total']} "
        f"({pct(summary['accuracy'])})**",
        f"- Unrunnable SQL: {pct(summary['unrunnable_rate'])}; "
        f"unsafe SQL: {pct(summary['unsafe_rate'])}",
        "- Outcomes: "
        + ", ".join(f"{name} {count}" for name, count in sorted(summary["outcomes"].items())),
        "- Per-database accuracy (information only): "
        + ", ".join(f"{seed}: {pct(v)}" for seed, v in summary["per_db_accuracy"].items()),
        "",
        "| Category | Correct |",
        "|---|---|",
    ]
    for name, (correct, total) in summary["by_category"].items():
        lines.append(f"| {name} | {correct}/{total} |")
    lines += ["", "| Q | Outcome | Question |", "|---|---|---|"]
    for r in results:
        lines.append(f"| {r['number']} | {r['outcome']} | {r['question']} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--base-url", default=DEFAULT_URL)
    parser.add_argument("--label", default="baseline")
    parser.add_argument(
        "--prompt-version",
        default=DEFAULT_VERSION,
        choices=sorted(PROMPTS),
        help=f"prompt to use (default: {DEFAULT_VERSION})",
    )
    parser.add_argument("--only", help="comma-separated question ids, for a quick trial")
    parser.add_argument(
        "--dataset",
        type=Path,
        help="a generated dataset file (eval/datasets/*.jsonl) instead of the 42 seed questions",
    )
    parser.add_argument(
        "--rescore",
        metavar="LABEL",
        help="re-score the saved replies of an earlier run (no model call), "
        "e.g. after a scoring rule changed; writes the new results under --label",
    )
    parser.add_argument("--out-dir", type=Path, default=RESULTS_DIR)
    args = parser.parse_args(argv)

    entries, seeds = GOLD, config.SEEDS
    if args.dataset:
        entries, seeds = load_dataset(args.dataset)
    if args.only:
        wanted = set(args.only.split(","))
        entries = tuple(e for e in entries if str(e[0]) in wanted)

    if args.rescore:
        saved = json.loads((args.out_dir / f"{args.rescore}.json").read_text())
        responses = {r["number"]: r["response"] for r in saved["results"]}
        entries = tuple(e for e in entries if e[0] in responses)
        args.model = saved["meta"]["model"]
        args.prompt_version = saved["meta"]["prompt_version"]
        generate = None
    else:
        generate = ollama_generate(args.model, args.base_url)
    with tempfile.TemporaryDirectory() as directory:
        connections = build_databases(Path(directory), seeds)
        results = []
        for entry in entries:
            response = (
                responses[entry[0]]
                if args.rescore
                else generate(build_prompt(entry[1], version=args.prompt_version))
            )
            result = evaluate(entry, response, connections)
            print(f"Q{result['number']}: {result['outcome']}", flush=True)
            results.append(result)
        for connection in connections.values():
            connection.close()

    meta = {
        "label": args.label,
        "model": args.model,
        "prompt_version": args.prompt_version,
        "dataset": args.dataset.name if args.dataset else "seed questions (42)",
        "today": config.PINNED_TODAY.isoformat(),
        "when": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    summary = summarize(results)
    markdown = render_markdown(meta, summary, results)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / f"{args.label}.json").write_text(
        json.dumps({"meta": meta, "summary": summary, "results": results},
                   ensure_ascii=False, indent=2, default=str)
    )
    (args.out_dir / f"{args.label}.md").write_text(markdown)
    print()
    print(markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
