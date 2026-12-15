import json
from pathlib import Path

import pytest

from src.extraction_schema import has_time_of_day_cue

DATASET = Path(__file__).resolve().parent.parent / "data" / "journal_dataset.json"


@pytest.mark.parametrize(
    "text",
    [
        "Watched anime tonight.",
        "Read for an hour this morning",
        "Played games in the afternoon",
        "watched a drama in the evening",
        "Read before going to sleep",
        "Read a novel before bed.",
        "Watched anime after dinner",
        "Read manga over breakfast",
        "Listened during my lunch break",
        "Watched at 7am",
        "Read at 9:30 PM",
        "Played at 9 p.m.",
        "Watched at 21:30",
        "Read at 5 o'clock",
        "Watched after work",
        "今夜は読書をした",
        "朝に漫画を読んだ",
        "午後にアニメを見た",
        "Watched Midnight Diner",  # a cue word in a title still counts
    ],
)
def test_entries_with_a_time_cue(text):
    assert has_time_of_day_cue(text)


@pytest.mark.parametrize(
    "text",
    [
        "Watched Fire Force for 45 minutes.",
        "Watched 7 episodes of anime.",
        "Played 10 games yesterday",
        "Read for 90 minutes on Friday",
        "Watched anime for 30 minutes last week",
        "Read bedrock facts",  # "bed" only counts as a whole word
        "I did an amazing specimen study",
        "",
        None,
    ],
)
def test_entries_without_a_time_cue(text):
    assert not has_time_of_day_cue(text)


def test_every_labeled_dataset_entry_has_a_cue_and_almost_no_unlabeled_one_does():
    cases = json.loads(DATASET.read_text())
    labeled = [c for c in cases if any(r["time_of_day"] for r in c["expected"])]
    unlabeled = [c for c in cases if c not in labeled]

    # The labeled phrases were written for this dataset, so this checks the
    # cue list covers them, not that it covers all real phrasing.
    assert all(has_time_of_day_cue(c["entry"]) for c in labeled)
    # The few unlabeled entries with a cue are a title containing 夜 and a
    # "planning to watch X tonight" non-event.
    assert sum(has_time_of_day_cue(c["entry"]) for c in unlabeled) <= 3
