"""Build the generated text-to-SQL dataset (train, validation, two test sets).

    uv run python -m eval.build_dataset [--out DIR]

Splits (ADR 0002):
- train / validation: instances of "seen" query types, verified on the training
  databases (config.TRAIN_SEEDS).
- test_in_distribution: new instances of the same query types, verified on the
  evaluation databases (config.SEEDS).
- test_unseen_types: whole query types that never appear in train or validation,
  verified on the evaluation databases.

Every instance has two wordings; both wordings stay in the same split, so a
paraphrase can never leak across the train/test line. Output is deterministic.
"""

import argparse
import json
import random
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

from eval import config, generator, sql_safety, templates
from eval.gold_queries import GOLD, UNANSWERABLE

DATASET_SEED = 2026
INSTANCES_PER_TYPE = 15
ROLE_PLAN_SEEN = ["train"] * 11 + ["validation"] * 2 + ["test"] * 2
ROLE_PLAN_UNSEEN = ["test_unseen"] * INSTANCES_PER_TYPE
FILES = {
    "train": "train.jsonl",
    "validation": "validation.jsonl",
    "test": "test_in_distribution.jsonl",
    "test_unseen": "test_unseen_types.jsonl",
}
VERIFIED_ON = {"train": "train", "validation": "train", "test": "eval", "test_unseen": "eval"}
MAX_ROWS = 30
MAX_ATTEMPTS = 800


def _normalize(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def open_databases(directory: Path) -> dict[str, list[sqlite3.Connection]]:
    dbs = {}
    for name, seeds in (("train", config.TRAIN_SEEDS), ("eval", config.SEEDS)):
        dbs[name] = []
        for seed in seeds:
            path = directory / f"seed_{seed}.db"
            generator.build_database(seed, path)
            dbs[name].append(sql_safety.open_read_only(path))
    return dbs


def verify(instance: templates.Instance, connections, require_differ: bool) -> bool:
    """Does this instance's gold SQL give a clean, unambiguous answer everywhere?"""
    if instance.base_sql == UNANSWERABLE:
        return True
    today = config.PINNED_TODAY
    results = []
    for connection in connections:
        status, rows = sql_safety.execute(connection, instance.sql, today)
        if status != sql_safety.OK:
            return False
        if instance.no_data:
            if rows != [(0,)]:
                return False
        elif not rows or len(rows) > MAX_ROWS:
            return False
        if any(value is None for row in rows for value in row):
            return False

        full = None
        if instance.expect_rows is not None or instance.tie_check:
            status, full = sql_safety.execute(connection, instance.base_sql, today)
            if status != sql_safety.OK:
                return False

        if instance.expect_rows is not None and len(full) != instance.expect_rows:
            return False
        if instance.positive and not rows[0][0] > 0:
            return False
        if instance.tie_check:
            values = [row[-1] for row in full]
            top = values[: instance.tie_check + 1]
            if len(values) < instance.tie_check or len(set(top)) != len(top):
                return False
        results.append(repr(rows))
    if require_differ and not instance.no_data and len(set(results)) == 1:
        return False
    return True


def wordings(instance: templates.Instance, rng: random.Random, used: set) -> list[str] | None:
    """Two distinct questions for one instance, not used anywhere else."""
    patterns = rng.sample(list(instance.wordings), 2)
    questions = []
    for pattern in patterns:
        for _ in range(8):
            text = templates.render(pattern, instance.slots, rng, noise=rng.random() < 0.5)
            key = _normalize(text)
            if key not in used and key not in {_normalize(q) for q in questions}:
                questions.append(text)
                break
        else:
            return None
    return questions


def build(databases) -> dict[str, list[dict]]:
    rng = random.Random(DATASET_SEED)
    seed_questions = {_normalize(entry[1]) for entry in GOLD}
    used_questions, used_keys = set(seed_questions), set()
    splits = {name: [] for name in FILES}
    counters = Counter()

    for template in templates.TEMPLATES:
        plan = ROLE_PLAN_UNSEEN if template.unseen else ROLE_PLAN_SEEN
        for role in plan:
            connections = databases[VERIFIED_ON[role]]
            require_differ = role in ("test", "test_unseen")
            for _ in range(MAX_ATTEMPTS):
                instance = template.build(rng)
                key = instance.key or instance.sql
                if key in used_keys or not verify(instance, connections, require_differ):
                    continue
                questions = wordings(instance, rng, used_questions)
                if questions is None:
                    continue
                used_keys.add(key)
                used_questions.update(_normalize(q) for q in questions)
                counters[template.type_id, role] += 1
                number = counters[template.type_id, role]
                for index, question in enumerate(questions):
                    splits[role].append(
                        {
                            "id": f"{role}-{template.type_id}-{number:02d}-{'ab'[index]}",
                            "type": template.type_id,
                            "group": template.group,
                            "instance": f"{template.type_id}-{role}-{number:02d}",
                            "question": question,
                            "sql": instance.sql,
                            "ordered": instance.ordered,
                            "no_data": instance.no_data,
                            "label_only_ok": instance.label_only_ok,
                            "verified_on": VERIFIED_ON[role],
                        }
                    )
                break
            else:
                raise RuntimeError(f"could not fill {template.type_id} for {role}")
    return splits


def write(splits: dict[str, list[dict]], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, records in splits.items():
        text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
        (out / FILES[name]).write_text(text)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=config.DATASET_DIR)
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as directory:
        databases = open_databases(Path(directory))
        splits = build(databases)
        for connections in databases.values():
            for connection in connections:
                connection.close()
    write(splits, args.out)
    for name, records in splits.items():
        types = len({r["type"] for r in records})
        print(f"{FILES[name]}: {len(records)} questions, {len(records) // 2} instances, {types} types")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
