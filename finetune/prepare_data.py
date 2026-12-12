"""Turn the generated dataset into MLX-LM training files.

    uv run python -m finetune.prepare_data [--out DIR]

Writes finetune/data/train.jsonl and valid.jsonl in MLX-LM's chat format: one
user message (the `baseline-v1` prompt with the question) and one assistant
message (the gold SQL, or the word UNANSWERABLE). Only the training and
validation splits are used; the two test sets are never written here.

"Today is ..." is set to a different random date in every example. The SQL is
written against 'now', so the model should learn to ignore the date.
"""

import argparse
import json
import random
from datetime import date, timedelta
from pathlib import Path

from eval import config
from eval.build_dataset import FILES
from eval.prompt import BASELINE, build_prompt

OUT_DIR = Path(__file__).resolve().parent / "data"
SHUFFLE_SEED = 7
DATE_RANGE = (date(2026, 1, 15), date(2027, 6, 30))


def _random_date(rng: random.Random) -> date:
    span = (DATE_RANGE[1] - DATE_RANGE[0]).days
    return DATE_RANGE[0] + timedelta(days=rng.randint(0, span))


def to_chat(records: list[dict], rng: random.Random) -> list[dict]:
    return [
        {
            "messages": [
                {
                    "role": "user",
                    "content": build_prompt(
                        r["question"], today=_random_date(rng), version=BASELINE
                    ),
                },
                {"role": "assistant", "content": r["sql"]},
            ]
        }
        for r in records
    ]


def read(name: str) -> list[dict]:
    path = config.DATASET_DIR / FILES[name]
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def build() -> dict[str, list[dict]]:
    rng = random.Random(SHUFFLE_SEED)
    train = read("train")
    rng.shuffle(train)  # instances are stored in order; training should be mixed
    return {
        "train": to_chat(train, rng),
        "valid": to_chat(read("validation"), rng),
    }


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, examples in build().items():
        text = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in examples)
        (args.out / f"{name}.jsonl").write_text(text)
        longest = max(len(e["messages"][0]["content"]) + len(e["messages"][1]["content"])
                      for e in examples)
        print(f"{name}.jsonl: {len(examples)} examples, longest about {longest // 3} tokens")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
