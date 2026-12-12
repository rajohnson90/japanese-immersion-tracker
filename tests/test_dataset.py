"""The generated dataset: well-formed, leak-free, in sync with its generator."""

import json
import tempfile
from pathlib import Path

import pytest

from eval import build_dataset, config, scoring
from eval.build_dataset import FILES
from eval.gold_queries import GOLD, UNANSWERABLE
from eval.prompt import build_prompt
from eval.run_baseline import build_databases, load_dataset, run, summarize


def _read(directory: Path, name: str):
    return [json.loads(line) for line in (directory / FILES[name]).read_text().splitlines()]


@pytest.fixture(scope="module")
def data():
    return {name: _read(config.DATASET_DIR, name) for name in FILES}


def test_committed_files_match_the_generator(data):
    with tempfile.TemporaryDirectory() as directory:
        databases = build_dataset.open_databases(Path(directory))
        splits = build_dataset.build(databases)
    assert splits == data, "run `python -m eval.build_dataset` and commit the result"


def test_sizes(data):
    sizes = {name: len(records) for name, records in data.items()}
    assert sizes["train"] > 400 and sizes["validation"] >= 80
    assert sizes["test"] >= 80 and sizes["test_unseen"] >= 100


def test_unseen_types_never_appear_in_training(data):
    seen = {r["type"] for r in data["train"]} | {r["type"] for r in data["validation"]}
    unseen = {r["type"] for r in data["test_unseen"]}
    assert unseen and not (seen & unseen)
    assert {r["type"] for r in data["test"]} <= seen


def test_no_sql_or_question_is_shared_between_splits(data):
    sql_by_split = {
        name: {r["sql"] for r in records if r["sql"] != UNANSWERABLE}
        for name, records in data.items()
    }
    names = list(data)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            assert not (sql_by_split[a] & sql_by_split[b]), (a, b)
    questions = [r["question"].lower() for records in data.values() for r in records]
    assert len(questions) == len(set(questions))
    seed_questions = {entry[1].lower() for entry in GOLD}
    assert not (set(questions) & seed_questions)


def test_both_wordings_of_an_instance_share_a_split_and_sql(data):
    for records in data.values():
        by_instance = {}
        for r in records:
            by_instance.setdefault(r["instance"], []).append(r)
        for group in by_instance.values():
            assert len(group) == 2
            assert group[0]["sql"] == group[1]["sql"]
            assert group[0]["question"] != group[1]["question"]


def test_verified_on_matches_the_split(data):
    assert {r["verified_on"] for r in data["train"] + data["validation"]} == {"train"}
    assert {r["verified_on"] for r in data["test"] + data["test_unseen"]} == {"eval"}


@pytest.mark.parametrize("name", list(FILES))
def test_a_perfect_model_scores_everything(name, tmp_path):
    entries, seeds = load_dataset(config.DATASET_DIR / FILES[name])
    table = {build_prompt(e[1]): e[2] for e in entries}
    connections = build_databases(tmp_path, seeds)
    try:
        results = run(lambda prompt: table[prompt], connections, entries)
    finally:
        for connection in connections.values():
            connection.close()
    summary = summarize(results)
    assert summary["correct"] == summary["total"], [
        r["question"] for r in results if r["outcome"] != scoring.CORRECT
    ][:5]
