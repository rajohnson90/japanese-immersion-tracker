"""DSPy program and scoring metric for the Japanese-immersion journal
extraction prompt (the homework 10 ADR). The metric functions (Decisions 4,
6, 7, 8, 9, 10, 11) are pure stdlib and need no model to test. The DSPy
Signature, Module, and dspy_metric wrapper need `dspy`, but never load a
model themselves (that's the caller's job via configure_ollama_lm), so they
stay testable against dspy.utils.DummyLM instead of a live Ollama server
(matching the Unit test approach in the homework 10 ADR).

Schema (title, medium, minutes, date, time_of_day): see the "Beginning Prompt" in
the homework 10 ADR. `count` was dropped from that prompt after Decision 5C
settled on one record per episode instead of a count field.
"""

import difflib
import json
import re
import unicodedata
from datetime import date

import dspy

# Decision 8: title, minutes, and medium matter most to the user personally;
# date is the odd one out. These exact numbers are an implementation default,
# not something the ADR pinned down, so they're easy to retune later.
#
# time_of_day was added after the original weights were set (0.35/0.30/0.20/
# 0.15). It takes 0.10 and the others were scaled down, keeping the same
# order: title, minutes, medium, date, time_of_day. Both-null counts as a
# match, so records without a time of day score the same as before.
FIELD_WEIGHTS = {
    "title": 0.30,
    "minutes": 0.25,
    "medium": 0.20,
    "date": 0.15,
    "time_of_day": 0.10,
}

# Decision 10: fixed 5-minute tolerance window.
MINUTES_TOLERANCE = 5


def normalize_title(title):
    """Decision 9: normalize away case, spacing, punctuation, and diacritics.

    Diacritics are stripped via Unicode NFKD decomposition (e.g. Reënde ->
    Reende), which leaves kana/kanji untouched since those aren't composed
    of a base character plus a combining mark.
    """
    if title is None:
        return ""
    decomposed = unicodedata.normalize("NFKD", title)
    without_marks = "".join(c for c in decomposed if not unicodedata.combining(c))
    lowered = without_marks.lower()
    without_punctuation = re.sub(r"[^\w\s]", "", lowered, flags=re.UNICODE)
    return re.sub(r"\s+", " ", without_punctuation).strip()


def normalize_date(value):
    """Parse an ISO date string into a date object for comparison; pass
    through unparseable or non-string values unchanged so callers can still
    fall back to equality.
    """
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return value.strip()
    return value


def title_score(expected, predicted):
    return 1.0 if normalize_title(expected) == normalize_title(predicted) else 0.0


def medium_score(expected, predicted):
    if predicted is None:
        return 0.0
    return (
        1.0 if str(expected).strip().lower() == str(predicted).strip().lower() else 0.0
    )


def minutes_score(expected, predicted, tolerance=MINUTES_TOLERANCE):
    if expected is None and predicted is None:
        return 1.0
    if expected is None or predicted is None:
        return 0.0
    try:
        return 1.0 if abs(float(expected) - float(predicted)) <= tolerance else 0.0
    except (TypeError, ValueError):
        return 0.0


def date_score(expected, predicted):
    if expected is None or predicted is None:
        return 1.0 if expected == predicted else 0.0
    return 1.0 if normalize_date(expected) == normalize_date(predicted) else 0.0


def time_of_day_score(expected, predicted):
    """Exact bucket match (morning, afternoon, night), case-insensitive.
    Missing, null, and empty string all mean "not stated", so two of those
    match each other, and a guessed bucket for an unstated one scores 0.
    """

    def clean(value):
        if value is None:
            return None
        value = str(value).strip().lower()
        return value or None

    return 1.0 if clean(expected) == clean(predicted) else 0.0


def record_score(expected, predicted):
    """Decision 4/8: weighted sum of per-field scores, each in [0, 1]."""
    scores = {
        "title": title_score(expected.get("title"), predicted.get("title")),
        "medium": medium_score(expected.get("medium"), predicted.get("medium")),
        "minutes": minutes_score(expected.get("minutes"), predicted.get("minutes")),
        "date": date_score(expected.get("date"), predicted.get("date")),
        "time_of_day": time_of_day_score(
            expected.get("time_of_day"), predicted.get("time_of_day")
        ),
    }
    return sum(FIELD_WEIGHTS[field] * value for field, value in scores.items())


def _title_similarity(a, b):
    return difflib.SequenceMatcher(None, normalize_title(a), normalize_title(b)).ratio()


def _date_distance_days(a, b):
    norm_a, norm_b = normalize_date(a), normalize_date(b)
    if isinstance(norm_a, date) and isinstance(norm_b, date):
        return abs((norm_a - norm_b).days)
    return 0 if norm_a == norm_b else 10**6


def match_records(expected, predicted):
    """Decision 6: greedy best-match pairing by title similarity, then date
    closeness as a tiebreak. This is a greedy approximation, not an optimal
    assignment, which keeps it simple to explain and spot-check at the cost
    of occasionally picking a slightly worse pairing than the true optimum.

    Returns (pairs, missing_indices, extra_indices), where pairs is a list
    of (expected_index, predicted_index), missing_indices are expected
    records with no predicted match, and extra_indices are predicted
    records with no expected match.
    """
    candidates = []
    for ei, exp in enumerate(expected):
        for pi, pred in enumerate(predicted):
            similarity = _title_similarity(exp.get("title"), pred.get("title"))
            distance = _date_distance_days(exp.get("date"), pred.get("date"))
            candidates.append((similarity, -distance, ei, pi))
    candidates.sort(key=lambda c: (-c[0], -c[1]))

    used_expected, used_predicted = set(), set()
    pairs = []
    for _similarity, _neg_distance, ei, pi in candidates:
        if ei in used_expected or pi in used_predicted:
            continue
        used_expected.add(ei)
        used_predicted.add(pi)
        pairs.append((ei, pi))

    missing = [i for i in range(len(expected)) if i not in used_expected]
    extra = [i for i in range(len(predicted)) if i not in used_predicted]
    return pairs, missing, extra


def score_entry(expected, predicted):
    """Decision 11: F1-style combination of precision and recall, where a
    matched pair's "correctness" is its continuous field-weighted score
    (Decision 4) instead of a hard 1/0 match. A missing expected record
    drags down recall; an extra predicted record drags down precision;
    both are penalized equally, as F1 does.
    """
    n_expected, n_predicted = len(expected), len(predicted)
    if n_expected == 0 and n_predicted == 0:
        return 1.0

    pairs, _missing, _extra = match_records(expected, predicted)
    matched_score_sum = sum(
        record_score(expected[ei], predicted[pi]) for ei, pi in pairs
    )

    recall = matched_score_sum / n_expected if n_expected else 0.0
    precision = matched_score_sum / n_predicted if n_predicted else 0.0
    if precision == 0.0 and recall == 0.0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def parse_predicted_json(raw_text):
    """Decision 7: valid output is JSON that parses to a list. Anything else
    (parse failure, or valid JSON that isn't a list) is invalid.

    Returns (records, valid). records is [] when invalid.
    """
    try:
        parsed = json.loads(raw_text)
    except (json.JSONDecodeError, TypeError):
        return [], False
    if not isinstance(parsed, list):
        return [], False
    return parsed, True


def score_prediction(expected, raw_text):
    """Score a model's raw text output against the expected records.

    Decision 7: invalid JSON always scores 0, regardless of what expected
    says, so the invalid-JSON rate can be tracked separately from content
    accuracy on valid output.
    """
    predicted, valid_json = parse_predicted_json(raw_text)
    if not valid_json:
        return {"score": 0.0, "valid_json": False}
    return {"score": score_entry(expected, predicted), "valid_json": True}


# Ollama's default local HTTP address; the 8B model is pulled separately via
# `ollama pull llama3.1:8b-instruct-q4_K_M` (Decision 1, 18), not by this code.
OLLAMA_API_BASE = "http://localhost:11434/v1"
OLLAMA_MODEL = "llama3.1:8b-instruct-q4_K_M"
# ADR 0001: temperature 0 everywhere, so the app behaves as it was optimized and
# measured (the same entry extracts the same way each time).
OLLAMA_TEMPERATURE = 0.0
# A reply is at most a few hundred tokens (a 9-record entry is about 600). Without
# a cap, a model that falls into a loop at temperature 0 never stops, and the app
# waits forever. The timeout covers a server that is stuck rather than slow.
OLLAMA_MAX_TOKENS = 2048
OLLAMA_TIMEOUT_SECONDS = 120


class ExtractJournalEntries(dspy.Signature):
    """You extract Japanese-immersion log entries from a personal journal entry.

    Return a JSON list. Each item has:
    - title (string, or null if no specific title is stated)
    - medium (one of: novel, manga, anime, drama, film, game, other)
    - minutes (integer, or null if not stated)
    - date (YYYY-MM-DD)
    - time_of_day (morning, afternoon, or night, or null). Use null unless
      the entry says when in the day it happened, either in words (morning,
      noon, afternoon, evening, tonight, before bed) or as a clock time
      (7am, 21:30). Never guess a time of day from the medium or the
      activity. morning is 5:00am-11:59am, afternoon is 12:00pm-4:59pm,
      night is 5:00pm-4:59am, so evening, tonight, and before bed are night

    Return only the JSON.
    """

    today: str = dspy.InputField(desc="Today's date, in YYYY-MM-DD format")
    entry: str = dspy.InputField(desc="A personal Japanese-immersion journal entry")
    entries_json: str = dspy.OutputField(
        desc="A JSON list of extracted entries, and nothing else"
    )


class JournalExtractor(dspy.Module):
    """Thin wrapper around dspy.Predict so MIPROv2 has instructions and demos
    to optimize. Deliberately plain dspy.Predict, not a constrained/structured
    output type, since this assignment specifically excludes constrained
    sampling (no .select/.choice-style grammars).
    """

    def __init__(self):
        super().__init__()
        self.extract = dspy.Predict(ExtractJournalEntries)

    def forward(self, today, entry):
        return self.extract(today=today, entry=entry)


def dspy_metric(example, prediction, trace=None):
    """DSPy-metric-shaped wrapper (Decisions 2, 4, 12): scores prediction.entries_json
    against example.expected using score_prediction, and returns a plain
    float so MIPROv2 gets Decision 4's continuous partial credit instead of
    a pass/fail bool.
    """
    return score_prediction(example.expected, prediction.entries_json)["score"]


def configure_ollama_lm(model=OLLAMA_MODEL, api_base=OLLAMA_API_BASE):
    """Point DSPy at the local Ollama server (Decision 15 in the homework 11
    ADR) through its OpenAI-compatible endpoint. ChatAdapter's
    use_json_adapter_fallback retries a failed parse with constrained
    JSON-mode generation instead of surfacing a raw parse error -
    homework 10's Decision 2 disabled this for its no-constrained-
    sampling grading rule, but that rule no longer applies, so it's left
    on here for every caller (extraction and Ask Llama alike).

    dspy.configure() can only be called again from the same thread that
    first called it, so call this directly only once, from a known
    thread (e.g. the main thread at app startup) - everywhere else,
    call ensure_ollama_lm_configured() instead.
    """
    lm = dspy.LM(
        f"openai/{model}",
        api_base=api_base,
        api_key="ollama",
        temperature=OLLAMA_TEMPERATURE,
        max_tokens=OLLAMA_MAX_TOKENS,
        timeout=OLLAMA_TIMEOUT_SECONDS,
    )
    adapter = dspy.ChatAdapter()
    dspy.configure(lm=lm, adapter=adapter)
    return lm, adapter


_configured = False


def ensure_ollama_lm_configured(model=OLLAMA_MODEL, api_base=OLLAMA_API_BASE):
    """Call configure_ollama_lm() at most once per process.

    extraction.py and ask_llama.py each run on their own freshly spawned
    QThread (Decision 12), and each lazily configures DSPy the first
    time its own flow runs. If extraction runs first on one thread and
    Ask Llama later runs on a different thread, a second direct call to
    configure_ollama_lm() would raise - DSPy only allows the thread that
    first configured it to change it again. Guarding with this flag
    means the second caller's attempt is just a no-op; reading the
    already-configured settings from a different thread is fine, only
    changing them isn't.
    """
    global _configured
    if not _configured:
        configure_ollama_lm(model, api_base)
        _configured = True


def load_dataset(path):
    """Load data/journal_dataset.json and return {"train": [...], "validation": [...],
    "test": [...]} of dspy.Example, each with inputs today/entry and a carried-through
    expected field dspy_metric scores against.
    """
    with open(path) as f:
        cases = json.load(f)

    splits = {"train": [], "validation": [], "test": []}
    for case in cases:
        example = dspy.Example(
            today=case["today"],
            entry=case["entry"],
            expected=case["expected"],
        ).with_inputs("today", "entry")
        splits[case["split"]].append(example)
    return splits


def evaluate_module(module, examples):
    """Run module over examples and report both the mean score (Decision 4)
    and the invalid-JSON rate (Decision 7) separately, since dspy_metric
    collapses both into one float and loses the invalid_json flag.
    """
    results = []
    for example in examples:
        prediction = module(**example.inputs())
        results.append(score_prediction(example.expected, prediction.entries_json))

    mean_score = sum(r["score"] for r in results) / len(results)
    invalid_json_rate = sum(1 for r in results if not r["valid_json"]) / len(results)
    return {"mean_score": mean_score, "invalid_json_rate": invalid_json_rate}


# --- Per-field report -------------------------------------------------------
# The metric above is one number across all fields. This breaks it down, so
# a field such as time_of_day can be judged on its own.

REPORT_FIELDS = ("title", "medium", "minutes", "date", "time_of_day")


def field_results(expected, predicted, entry_text=None):
    """Pair predicted records with expected ones (Decision 6) and score each
    field of each pair. Returns one dict per entry with the per-pair scores,
    the counts of missing and extra records, and the time_of_day details.

    time_of_day is also scored "as the app sees it": the app maps words like
    "evening" to night (clean_time_of_day) and, when entry_text is given, drops
    the value if the entry has no time-of-day cue. The metric does neither.
    """
    from src.extraction_schema import clean_time_of_day, has_time_of_day_cue

    stated_in_text = True if entry_text is None else has_time_of_day_cue(entry_text)

    pairs, missing, extra = match_records(expected, predicted)
    scored = []
    for ei, pi in pairs:
        exp, pred = expected[ei], predicted[pi]
        scores = {
            "title": title_score(exp.get("title"), pred.get("title")),
            "medium": medium_score(exp.get("medium"), pred.get("medium")),
            "minutes": minutes_score(exp.get("minutes"), pred.get("minutes")),
            "date": date_score(exp.get("date"), pred.get("date")),
            "time_of_day": time_of_day_score(
                exp.get("time_of_day"), pred.get("time_of_day")
            ),
        }
        expected_tod = clean_time_of_day(exp.get("time_of_day"))
        raw_tod = clean_time_of_day(pred.get("time_of_day"))
        predicted_tod = raw_tod if stated_in_text else None
        scored.append(
            {
                "scores": scores,
                "tod_stated": expected_tod is not None,
                "tod_app_correct": expected_tod == predicted_tod,
                "tod_guessed_as_written": expected_tod is None and raw_tod is not None,
                "tod_app_guessed": expected_tod is None and predicted_tod is not None,
            }
        )
    return {"pairs": scored, "missing": len(missing), "extra": len(extra)}


def summarize_field_results(results, invalid_json=0):
    """Combine field_results() over many entries into one report."""
    pairs = [pair for r in results for pair in r["pairs"]]
    n = len(pairs)

    def mean(values):
        return sum(values) / len(values) if values else None

    stated = [p for p in pairs if p["tod_stated"]]
    unstated = [p for p in pairs if not p["tod_stated"]]
    return {
        "entries": len(results) + invalid_json,
        "invalid_json": invalid_json,
        "matched_records": n,
        "missing_records": sum(r["missing"] for r in results),
        "extra_records": sum(r["extra"] for r in results),
        "field_accuracy": {
            f: mean([p["scores"][f] for p in pairs]) for f in REPORT_FIELDS
        },
        "time_of_day": {
            "stated": len(stated),
            "unstated": len(unstated),
            # Of records where the entry gives a time of day: how often the
            # model's bucket was right as written, and right after the app's
            # cleanup (evening -> night).
            "recall_exact": mean([p["scores"]["time_of_day"] for p in stated]),
            "recall_as_app_sees_it": mean([float(p["tod_app_correct"]) for p in stated]),
            # Of records where it does not: how often the model made one up,
            # as written and after the app's cue check.
            "false_positive_as_written": mean(
                [float(p["tod_guessed_as_written"]) for p in unstated]
            ),
            "false_positive_as_app_sees_it": mean(
                [float(p["tod_app_guessed"]) for p in unstated]
            ),
        },
    }


def evaluate_fields(module, examples):
    """Run module over examples and return the per-field report."""
    results, invalid = [], 0
    for example in examples:
        prediction = module(**example.inputs())
        predicted, valid_json = parse_predicted_json(prediction.entries_json)
        if not valid_json:
            invalid += 1
            continue
        results.append(
            field_results(example.expected, predicted, entry_text=example.entry)
        )
    return summarize_field_results(results, invalid_json=invalid)
