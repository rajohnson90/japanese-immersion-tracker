"""Score the saved extraction prompt field by field, so time_of_day (and
every other field) can be judged on its own instead of inside one number.

    uv run python -m scripts.evaluate_extraction                  # test split
    uv run python -m scripts.evaluate_extraction --split validation

Needs Ollama running with the extraction model pulled. Runs the program
saved in data/optimized_journal_extractor.json at temperature 0. Per ADR
0001 the test split is for the final result, so run it once per prompt.
"""

import argparse
import json
from pathlib import Path

import dspy

from src import prompt_optimization as po
from src.extraction import OPTIMIZED_PROGRAM_PATH

DATASET = str(Path(__file__).resolve().parent.parent / "data" / "journal_dataset.json")


def pct(value):
    return "n/a" if value is None else f"{value:.1%}"


def print_report(report):
    print(f"entries: {report['entries']}  invalid JSON: {report['invalid_json']}")
    print(
        f"records matched: {report['matched_records']}  "
        f"missing: {report['missing_records']}  extra: {report['extra_records']}"
    )
    print("\nfield accuracy (matched records, exact):")
    for field, value in report["field_accuracy"].items():
        print(f"  {field:<12} {pct(value)}")
    tod = report["time_of_day"]
    print("\ntime_of_day:")
    print(f"  records whose entry states a time:   {tod['stated']}")
    print(f"    correct, as written by the model:  {pct(tod['recall_exact'])}")
    print(f"    correct, as the app sees it:       {pct(tod['recall_as_app_sees_it'])}")
    print(f"  records whose entry states no time:  {tod['unstated']}")
    print(f"    model made one up, as written:     {pct(tod['false_positive_as_written'])}")
    print(f"    model made one up, as app sees it: {pct(tod['false_positive_as_app_sees_it'])}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--split", choices=["train", "validation", "test"], default="test")
    parser.add_argument("--dataset", default=DATASET)
    parser.add_argument("--program", default=str(OPTIMIZED_PROGRAM_PATH))
    parser.add_argument("--model", default=po.OLLAMA_MODEL)
    parser.add_argument("--api-base", default=po.OLLAMA_API_BASE)
    parser.add_argument("--out", help="also write the report to this JSON file")
    args = parser.parse_args()

    lm = dspy.LM(
        f"openai/{args.model}",
        api_base=args.api_base,
        api_key="ollama",
        temperature=po.OLLAMA_TEMPERATURE,
    )
    dspy.configure(lm=lm, adapter=dspy.ChatAdapter())

    module = po.JournalExtractor()
    module.load(args.program)
    examples = po.load_dataset(args.dataset)[args.split]

    report = po.evaluate_fields(module, examples)
    print(f"split: {args.split} ({len(examples)} entries)\n")
    print_report(report)
    if args.out:
        with open(args.out, "w") as f:
            json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
