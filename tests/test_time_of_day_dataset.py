"""The relabeled extraction dataset (data/journal_dataset.json) carries
time_of_day on every expected record, and the entry text supports it."""

import json
import re
from pathlib import Path

import pytest

from scripts import add_time_of_day

DATASET = Path(__file__).resolve().parent.parent / "data" / "journal_dataset.json"
BUCKETS = {"morning", "afternoon", "night"}


@pytest.fixture(scope="module")
def cases():
    return json.loads(DATASET.read_text())


def test_every_expected_record_has_a_valid_time_of_day(cases):
    for case in cases:
        for record in case["expected"]:
            assert "time_of_day" in record, case["id"]
            assert record["time_of_day"] is None or record["time_of_day"] in BUCKETS


def test_a_good_share_of_each_split_mentions_a_time_of_day(cases):
    for split in ("train", "validation", "test"):
        in_split = [c for c in cases if c["split"] == split]
        labeled = [c for c in in_split if any(r["time_of_day"] for r in c["expected"])]
        assert 0.3 < len(labeled) / len(in_split) < 0.7, split


def test_all_three_buckets_appear(cases):
    found = {r["time_of_day"] for c in cases for r in c["expected"]}
    assert BUCKETS <= found


def test_a_labeled_bucket_always_has_a_matching_phrase_in_the_entry(cases):
    for case in cases:
        for record in case["expected"]:
            bucket = record["time_of_day"]
            if bucket:
                assert any(p in case["entry"] for p in add_time_of_day.PHRASES[bucket]), (
                    case["id"],
                    bucket,
                )


def test_unlabeled_cases_do_not_contain_a_time_phrase(cases):
    all_phrases = [p for phrases in add_time_of_day.PHRASES.values() for p in phrases]
    for case in cases:
        if not any(r["time_of_day"] for r in case["expected"]):
            for phrase in all_phrases:
                assert not re.search(rf"\b{re.escape(phrase)}\b", case["entry"]), (
                    case["id"],
                    phrase,
                )
