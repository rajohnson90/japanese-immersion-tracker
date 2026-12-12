"""Strict execution-match scoring (ADR 0002, "Metric").

A question scores 1 only if the model's result matches the gold result on
every database. Numbers match within 0.5 (minutes) or 0.05 (hours); strings
match exactly; row order counts only when the gold query is ordered.
"""

UNANSWERABLE = "UNANSWERABLE"

CORRECT = "correct"
WRONG_ROWS = "wrong_rows"
WRONG_COLUMNS = "wrong_columns"
UNRUNNABLE = "unrunnable"
UNSAFE = "unsafe"
WRONG_UNANSWERABLE = "wrong_unanswerable"  # gold and model disagree on UNANSWERABLE


def tolerance_for(gold_sql: str) -> float:
    return 0.05 if "/ 60.0" in gold_sql else 0.5


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def values_match(gold, got, tolerance: float) -> bool:
    if _is_number(gold) and _is_number(got):
        return abs(gold - got) <= tolerance
    return gold == got


def row_matches(gold_row, got_row, tolerance: float) -> bool:
    return len(gold_row) == len(got_row) and all(
        values_match(g, m, tolerance) for g, m in zip(gold_row, got_row)
    )


def compare(gold_rows, got_rows, ordered: bool, tolerance: float) -> str:
    """Return CORRECT, WRONG_ROWS, or WRONG_COLUMNS."""
    if gold_rows and got_rows and len(gold_rows[0]) != len(got_rows[0]):
        return WRONG_COLUMNS
    if len(gold_rows) != len(got_rows):
        return WRONG_ROWS
    if ordered:
        pairs = zip(gold_rows, got_rows)
        return (
            CORRECT
            if all(row_matches(g, m, tolerance) for g, m in pairs)
            else WRONG_ROWS
        )
    unused = list(got_rows)
    for gold_row in gold_rows:
        for index, got_row in enumerate(unused):
            if row_matches(gold_row, got_row, tolerance):
                del unused[index]
                break
        else:
            return WRONG_ROWS
    return CORRECT


# Single-winner questions ("most played", "when am I most likely", "best day"):
# the label alone is a complete answer, so a label-only result also scores.
LABEL_ONLY_OK = frozenset({11, 28, 30, 31, 32})


def normalize(number: int, gold_rows, got_rows, got_columns):
    """Accept the equivalent result shapes ADR 0002 allows.

    - Label-only answers to single-winner questions.
    - A comparison returned as one wide row (one column per item, named after
      the item) instead of one row per item.
    Returns the (gold_rows, got_rows) to compare.
    """
    if (
        number in LABEL_ONLY_OK
        and gold_rows
        and got_rows
        and len(gold_rows[0]) == 2
        and len(got_rows[0]) == 1
    ):
        gold_rows = [(row[0],) for row in gold_rows]
    if (
        len(gold_rows) > 1
        and len(gold_rows[0]) == 2
        and len(got_rows) == 1
        and len(got_rows[0]) == len(gold_rows)
    ):
        labels = {str(row[0]).lower(): row[0] for row in gold_rows}
        names = [str(name).lower() for name in got_columns]
        if set(names) == set(labels) and len(names) == len(labels):
            got_rows = [(labels[name], value) for name, value in zip(names, got_rows[0])]
    return gold_rows, got_rows


def is_unanswerable_reply(text: str) -> bool:
    return text.strip().strip(".`\"' ").upper() == UNANSWERABLE
