"""Re-run MIPROv2 on the journal extraction prompt and save the result to
data/optimized_journal_extractor.json (the file src/extraction.py loads).

Needed because the saved program stores its own instructions and demos, and
DSPy loads those over the Signature in code, so a new field such as
time_of_day only reaches the model after the program is optimized again.

Run from the repo root with Ollama running and the model pulled:

    uv run python -m scripts.optimize_extraction --auto light     # quick check
    uv run python -m scripts.optimize_extraction --auto medium    # final run

Follows ADR 0001: temperature 0 for the task model, DSPy's JSON fallback
off (no constrained sampling), the test split touched only once at the end.
The old optimized file is kept in git history; the new one is written only
after optimization finishes.
"""

import argparse
from pathlib import Path

import dspy

from src import prompt_optimization as po

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATASET = ROOT / "data" / "journal_dataset.json"
DEFAULT_OUT = ROOT / "data" / "optimized_journal_extractor.json"


def report(name, result):
    print(
        f"{name}: mean score {result['mean_score']:.3f}, "
        f"invalid JSON {result['invalid_json_rate']:.1%}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--auto", choices=["light", "medium", "heavy"], default="light")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--model", default=po.OLLAMA_MODEL)
    parser.add_argument("--api-base", default=po.OLLAMA_API_BASE)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--skip-baseline",
        action="store_true",
        help="skip scoring the un-optimized program on the validation split",
    )
    args = parser.parse_args()

    lm = dspy.LM(
        f"openai/{args.model}",
        api_base=args.api_base,
        api_key="ollama",
        temperature=po.OLLAMA_TEMPERATURE,
    )
    dspy.configure(lm=lm, adapter=dspy.ChatAdapter(use_json_adapter_fallback=False))

    splits = po.load_dataset(args.dataset)
    print({name: len(examples) for name, examples in splits.items()})

    student = po.JournalExtractor()
    if not args.skip_baseline:
        report("validation, un-optimized", po.evaluate_module(student, splits["validation"]))

    optimizer = dspy.MIPROv2(metric=po.dspy_metric, auto=args.auto, seed=args.seed)
    optimized = optimizer.compile(
        student, trainset=splits["train"], valset=splits["validation"]
    )

    report("validation, optimized", po.evaluate_module(optimized, splits["validation"]))
    report("test, optimized (run once)", po.evaluate_module(optimized, splits["test"]))

    optimized.save(args.out)
    print(f"saved {args.out}")


if __name__ == "__main__":
    main()
