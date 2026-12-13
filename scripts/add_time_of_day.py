"""One-time relabel of data/journal_dataset.json with time_of_day.

The original 300 cases had no time of day. This adds a time-of-day phrase to
about half of them ("... for 41 minutes today before bed.") and gives every
expected record a `time_of_day` key: morning, afternoon, night, or None when
the entry does not say. The rest of each case is unchanged, including its
split, so train, validation, and test keep the same entries.

Run once from the repo root:

    python3 scripts/add_time_of_day.py

It is deterministic (seeded by case id) and refuses to run twice. A multi-
record case only gets phrases when every sentence can be matched to exactly
one record by its minutes (and title); otherwise it stays all-None, which is
still a correct label because the text says nothing about time of day.

Bucket rule (ADR 0001): morning 5:00am-11:59am, afternoon 12:00pm-4:59pm,
night 5:00pm-4:59am.
"""

import json
import random
import re
import sys
from pathlib import Path

DATASET_PATH = Path(__file__).resolve().parent.parent / "data" / "journal_dataset.json"

PHRASES = {
    "morning": [
        "in the morning",
        "early in the morning",
        "before work",
        "over breakfast",
        "at 6am",
        "at 7am",
        "at 9:30am",
        "at 10am",
    ],
    "afternoon": [
        "in the afternoon",
        "after lunch",
        "during my lunch break",
        "at noon",
        "at 2pm",
        "at 3:30pm",
        "at 4:30pm",
    ],
    "night": [
        "at night",
        "late at night",
        "before bed",
        "after dinner",
        "at 6pm",
        "at 9pm",
        "at 11:30pm",
        "at 1am",
    ],
}
BUCKETS = list(PHRASES)

CASE_SHARE = 0.5  # share of cases that mention a time of day
SENTENCE_SHARE = 0.6  # within a multi-record case

MINUTES_RE = re.compile(r"\b(\d+) minutes?\b")


def split_sentences(entry: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", entry.strip()) if s]


def match_sentences_to_records(sentences, records):
    """A list of record indexes, one per sentence, or None if any sentence
    cannot be tied to exactly one record (or two sentences claim the same
    record).
    """
    assigned = []
    for sentence in sentences:
        found = MINUTES_RE.findall(sentence)
        if len(found) != 1:
            return None
        minutes = int(found[0])
        candidates = [i for i, r in enumerate(records) if r["minutes"] == minutes]
        with_title = [
            i
            for i in candidates
            if records[i]["title"] and records[i]["title"] in sentence
        ]
        if with_title:
            candidates = with_title
        else:
            candidates = [i for i in candidates if not records[i]["title"]]
        if len(candidates) != 1:
            return None
        assigned.append(candidates[0])
    if len(set(assigned)) != len(assigned) or len(assigned) != len(records):
        return None
    return assigned


def add_phrase(sentence: str, phrase: str) -> str:
    if sentence[-1] in ".!?":
        return f"{sentence[:-1]} {phrase}{sentence[-1]}"
    return f"{sentence} {phrase}"


def relabel_case(case: dict) -> None:
    for record in case["expected"]:
        record["time_of_day"] = None

    rng = random.Random(case["id"])
    if rng.random() >= CASE_SHARE:
        return

    sentences = split_sentences(case["entry"])
    records = case["expected"]
    if len(records) == 1 and len(sentences) == 1:
        assigned = [0]
    else:
        assigned = match_sentences_to_records(sentences, records)
    if assigned is None:
        return

    changed = False
    for index, record_index in enumerate(assigned):
        if len(assigned) > 1 and rng.random() >= SENTENCE_SHARE:
            continue
        bucket = rng.choice(BUCKETS)
        sentences[index] = add_phrase(sentences[index], rng.choice(PHRASES[bucket]))
        records[record_index]["time_of_day"] = bucket
        changed = True
    if changed:
        case["entry"] = " ".join(sentences)


def main() -> int:
    cases = json.loads(DATASET_PATH.read_text())
    if any("time_of_day" in r for c in cases for r in c["expected"]):
        print("Dataset already has time_of_day; nothing to do.")
        return 1

    for case in cases:
        relabel_case(case)

    DATASET_PATH.write_text(json.dumps(cases, ensure_ascii=False, indent=2) + "\n")

    labeled = [c for c in cases if any(r["time_of_day"] for r in c["expected"])]
    counts = {b: 0 for b in BUCKETS}
    for case in cases:
        for record in case["expected"]:
            if record["time_of_day"]:
                counts[record["time_of_day"]] += 1
    print(f"{len(labeled)} of {len(cases)} cases mention a time of day.")
    print("Records per bucket:", counts)
    by_split = {}
    for case in labeled:
        by_split[case["split"]] = by_split.get(case["split"], 0) + 1
    print("Labeled cases per split:", by_split)
    return 0


if __name__ == "__main__":
    sys.exit(main())
