import json
from unittest.mock import patch

import dspy
import pytest

from src import prompt_optimization
from src.prompt_optimization import (
    JournalExtractor,
    configure_ollama_lm,
    date_score,
    dspy_metric,
    ensure_ollama_lm_configured,
    evaluate_fields,
    evaluate_module,
    field_results,
    load_dataset,
    match_records,
    medium_score,
    minutes_score,
    normalize_title,
    parse_predicted_json,
    record_score,
    score_entry,
    score_prediction,
    summarize_field_results,
    time_of_day_score,
    title_score,
)


@pytest.fixture(autouse=True)
def reset_ollama_configured_flag():
    prompt_optimization._configured = False
    yield
    prompt_optimization._configured = False


def record(
    title="Fire Force",
    medium="anime",
    minutes=45,
    date="2026-01-01",
    time_of_day=None,
):
    return {
        "title": title,
        "medium": medium,
        "minutes": minutes,
        "date": date,
        "time_of_day": time_of_day,
    }


# --- normalize_title / title_score (Decision 9) ---


def test_normalize_title_ignores_case_spacing_and_punctuation():
    assert normalize_title("  Fire  Force!! ") == normalize_title("fire force")


def test_normalize_title_strips_diacritics_but_keeps_kanji():
    assert normalize_title("Reënde Kingdom") == normalize_title("Reende Kingdom")
    assert normalize_title("夜の道標") == "夜の道標"


def test_title_score_matches_after_normalization():
    assert title_score("Fire Force", "  fire force") == 1.0


def test_title_score_both_null_is_a_match():
    assert title_score(None, None) == 1.0


def test_title_score_null_expected_but_predicted_present_is_wrong():
    assert title_score(None, "Fire Force") == 0.0


def test_title_score_mismatch_is_zero():
    assert title_score("Fire Force", "Fire Emblem") == 0.0


# --- medium_score ---


def test_medium_score_case_insensitive_match():
    assert medium_score("anime", "Anime") == 1.0


def test_medium_score_mismatch_is_zero():
    assert medium_score("anime", "manga") == 0.0


def test_medium_score_missing_prediction_is_zero():
    assert medium_score("anime", None) == 0.0


# --- minutes_score (Decision 10: fixed 5-minute window) ---


def test_minutes_score_exact_match():
    assert minutes_score(45, 45) == 1.0


def test_minutes_score_within_tolerance():
    assert minutes_score(45, 50) == 1.0
    assert minutes_score(45, 40) == 1.0


def test_minutes_score_outside_tolerance():
    assert minutes_score(45, 51) == 0.0
    assert minutes_score(45, 39) == 0.0


def test_minutes_score_both_null_is_a_match():
    assert minutes_score(None, None) == 1.0


def test_minutes_score_one_null_is_wrong():
    assert minutes_score(45, None) == 0.0
    assert minutes_score(None, 45) == 0.0


# --- date_score ---


def test_date_score_exact_match():
    assert date_score("2026-01-01", "2026-01-01") == 1.0


def test_date_score_mismatch():
    assert date_score("2026-01-01", "2026-01-02") == 0.0


# --- record_score (Decision 4/8: weighted partial credit) ---


def test_record_score_perfect_match_is_one():
    assert record_score(record(), record()) == 1.0


def test_record_score_wrong_date_only_is_partial_credit():
    expected = record(date="2026-01-01")
    predicted = record(date="2026-01-02")
    score = record_score(expected, predicted)
    assert 0.0 < score < 1.0


def test_record_score_everything_wrong_is_zero():
    expected = record(
        title="A", medium="anime", minutes=10, date="2026-01-01", time_of_day="morning"
    )
    predicted = record(
        title="B", medium="novel", minutes=200, date="2026-06-01", time_of_day="night"
    )
    assert record_score(expected, predicted) == 0.0


# --- time_of_day_score ---


def test_time_of_day_score_matches_same_bucket_ignoring_case():
    assert time_of_day_score("night", "Night") == 1.0


def test_time_of_day_score_treats_missing_null_and_empty_as_the_same():
    assert time_of_day_score(None, None) == 1.0
    assert time_of_day_score(None, "") == 1.0
    assert time_of_day_score("", None) == 1.0


def test_time_of_day_score_penalizes_a_guess_when_none_was_stated():
    assert time_of_day_score(None, "morning") == 0.0


def test_time_of_day_score_penalizes_a_miss_when_one_was_stated():
    assert time_of_day_score("morning", None) == 0.0
    assert time_of_day_score("morning", "afternoon") == 0.0


def test_record_score_without_a_time_of_day_key_still_scores_as_before():
    old_style = {"title": "Fire Force", "medium": "anime", "minutes": 45, "date": "2026-01-01"}
    assert record_score(old_style, dict(old_style)) == 1.0


def test_record_score_wrong_time_of_day_only_loses_its_weight():
    expected = record(time_of_day="morning")
    predicted = record(time_of_day="night")
    assert record_score(expected, predicted) == pytest.approx(0.90)


def test_field_weights_sum_to_one():
    assert sum(prompt_optimization.FIELD_WEIGHTS.values()) == pytest.approx(1.0)


# --- match_records (Decision 6: best-match pairing) ---


def test_match_records_pairs_by_title_similarity():
    expected = [record(title="Fire Force"), record(title="Fire Emblem")]
    predicted = [record(title="Fire Emblem"), record(title="Fire Force")]

    pairs, missing, extra = match_records(expected, predicted)

    assert set(pairs) == {(0, 1), (1, 0)}
    assert missing == []
    assert extra == []


def test_match_records_reports_missing_and_extra():
    expected = [record(title="Fire Force"), record(title="Monster")]
    predicted = [record(title="Fire Force")]

    pairs, missing, extra = match_records(expected, predicted)

    assert pairs == [(0, 0)]
    assert missing == [1]
    assert extra == []


def test_match_records_handles_repeated_null_titles_by_date():
    expected = [
        record(title=None, date="2026-01-01"),
        record(title=None, date="2026-01-05"),
    ]
    predicted = [
        record(title=None, date="2026-01-05"),
        record(title=None, date="2026-01-01"),
    ]

    pairs, _missing, _extra = match_records(expected, predicted)

    assert set(pairs) == {(0, 1), (1, 0)}


# --- score_entry (Decision 11: F1-style missing/extra penalty) ---


def test_score_entry_perfect_match_is_one():
    records = [record(title="Fire Force"), record(title="Monster")]
    assert score_entry(records, records) == 1.0


def test_score_entry_both_empty_is_one():
    assert score_entry([], []) == 1.0


def test_score_entry_missing_record_lowers_score():
    expected = [record(title="Fire Force"), record(title="Monster")]
    predicted = [record(title="Fire Force")]
    assert 0.0 < score_entry(expected, predicted) < 1.0


def test_score_entry_hallucinated_extra_record_lowers_score():
    expected = [record(title="Fire Force")]
    predicted = [record(title="Fire Force"), record(title="Monster")]
    assert 0.0 < score_entry(expected, predicted) < 1.0


def test_score_entry_hallucinating_from_nothing_is_zero():
    assert score_entry([], [record()]) == 0.0


def test_score_entry_missing_everything_is_zero():
    assert score_entry([record()], []) == 0.0


# --- parse_predicted_json / score_prediction (Decision 7) ---


def test_parse_predicted_json_valid_list():
    records, valid = parse_predicted_json('[{"title": "A"}]')
    assert valid is True
    assert records == [{"title": "A"}]


def test_parse_predicted_json_invalid_syntax_is_invalid():
    records, valid = parse_predicted_json('[{"title": "A"}')  # missing closing bracket

    assert valid is False
    assert records == []


def test_parse_predicted_json_non_list_is_invalid():
    records, valid = parse_predicted_json('{"title": "A"}')

    assert valid is False
    assert records == []


def test_score_prediction_invalid_json_scores_zero_regardless_of_expected():
    result = score_prediction([], "not json at all")

    assert result == {"score": 0.0, "valid_json": False}


def test_score_prediction_valid_json_scores_content():
    expected = [record(title="Fire Force")]
    raw_text = '[{"title": "Fire Force", "medium": "anime", "minutes": 45, "date": "2026-01-01"}]'

    result = score_prediction(expected, raw_text)

    assert result == {"score": 1.0, "valid_json": True}


# --- JournalExtractor / dspy_metric / load_dataset ---
# These mock the LM (dspy.utils.DummyLM) per the Unit test approach in
# the homework 10 ADR, so no local model or Ollama server is needed.


def test_journal_extractor_wires_inputs_to_the_lm_and_returns_its_output():
    canned_json = '[{"title": "Fire Force", "medium": "anime", "minutes": 45, "date": "2026-01-01"}]'
    lm = dspy.utils.DummyLM([{"entries_json": canned_json}])

    with dspy.context(lm=lm):
        prediction = JournalExtractor()(
            today="2026-01-01", entry="Watched Fire Force for 45 minutes."
        )

    assert prediction.entries_json == canned_json


def test_dspy_metric_scores_prediction_against_example_expected():
    example = dspy.Example(
        today="2026-01-01",
        entry="Watched Fire Force for 45 minutes.",
        expected=[record(title="Fire Force")],
    ).with_inputs("today", "entry")
    prediction = dspy.Prediction(
        entries_json='[{"title": "Fire Force", "medium": "anime", "minutes": 45, "date": "2026-01-01"}]'
    )

    assert dspy_metric(example, prediction) == 1.0


def test_dspy_metric_scores_invalid_json_as_zero():
    example = dspy.Example(
        today="2026-01-01", entry="...", expected=[record()]
    ).with_inputs("today", "entry")
    prediction = dspy.Prediction(entries_json="not json")

    assert dspy_metric(example, prediction) == 0.0


def test_load_dataset_splits_examples_and_carries_expected(tmp_path):
    cases = [
        {
            "id": "case_0",
            "split": "train",
            "today": "2026-01-01",
            "entry": "Watched Fire Force for 45 minutes.",
            "expected": [record(title="Fire Force")],
        },
        {
            "id": "case_1",
            "split": "test",
            "today": "2026-02-01",
            "entry": "Read Monster for 30 minutes.",
            "expected": [
                record(title="Monster", medium="manga", minutes=30, date="2026-02-01")
            ],
        },
    ]
    dataset_path = tmp_path / "journal_dataset.json"
    dataset_path.write_text(json.dumps(cases))

    splits = load_dataset(dataset_path)

    assert len(splits["train"]) == 1
    assert len(splits["validation"]) == 0
    assert len(splits["test"]) == 1
    assert splits["train"][0].today == "2026-01-01"
    assert splits["train"][0].expected == [record(title="Fire Force")]
    assert set(splits["train"][0].inputs().keys()) == {"today", "entry"}


def test_load_dataset_rejects_unknown_split(tmp_path):
    cases = [
        {"id": "case_0", "split": "bogus", "today": "x", "entry": "x", "expected": []}
    ]
    dataset_path = tmp_path / "journal_dataset.json"
    dataset_path.write_text(json.dumps(cases))

    with pytest.raises(KeyError):
        load_dataset(dataset_path)


def test_evaluate_module_reports_mean_score_and_invalid_json_rate():
    examples = [
        dspy.Example(
            today="2026-01-01",
            entry="Watched Fire Force for 45 minutes.",
            expected=[record(title="Fire Force")],
        ).with_inputs("today", "entry"),
        dspy.Example(
            today="2026-01-02",
            entry="Something unparseable happened.",
            expected=[record(title="Fire Force")],
        ).with_inputs("today", "entry"),
    ]
    lm = dspy.utils.DummyLM(
        [
            {
                "entries_json": '[{"title": "Fire Force", "medium": "anime", "minutes": 45, "date": "2026-01-01"}]'
            },
            {"entries_json": "not valid json"},
        ]
    )

    with dspy.context(lm=lm):
        result = evaluate_module(JournalExtractor(), examples)

    assert result == {"mean_score": 0.5, "invalid_json_rate": 0.5}


# --- configure_ollama_lm (Decision 18) ---
# Only constructs dspy.LM/dspy.ChatAdapter objects; doesn't call Ollama, so
# this is safe and fast without a running server.


def test_configure_ollama_lm_points_at_the_given_model_and_server():
    lm, _adapter = configure_ollama_lm(
        model="some-model", api_base="http://example.invalid:1234/v1"
    )

    assert lm.model == "openai/some-model"
    assert lm.kwargs["api_base"] == "http://example.invalid:1234/v1"


def test_configure_ollama_lm_uses_temperature_zero():
    lm, _adapter = configure_ollama_lm()

    assert lm.kwargs["temperature"] == 0.0


def test_configure_ollama_lm_caps_reply_length_and_time():
    lm, _adapter = configure_ollama_lm()

    assert lm.kwargs["max_tokens"] == 2048
    assert lm.kwargs["timeout"] == 120


def test_configure_ollama_lm_allows_the_json_adapter_fallback():
    _lm, adapter = configure_ollama_lm()

    assert adapter.use_json_adapter_fallback is True


def test_configure_ollama_lm_sets_the_global_dspy_config():
    lm, adapter = configure_ollama_lm()

    assert dspy.settings.lm is lm
    assert dspy.settings.adapter is adapter


# --- ensure_ollama_lm_configured ---
# extraction.py and ask_llama.py each run on their own QThread, and DSPy
# only lets the thread that first configured it change it again - so a
# second caller must not reach dspy.configure() a second time.


def test_ensure_ollama_lm_configured_configures_on_first_call():
    with patch("src.prompt_optimization.configure_ollama_lm") as fake_configure:
        ensure_ollama_lm_configured()

    fake_configure.assert_called_once()


def test_ensure_ollama_lm_configured_is_a_no_op_on_later_calls():
    with patch("src.prompt_optimization.configure_ollama_lm") as fake_configure:
        ensure_ollama_lm_configured()
        ensure_ollama_lm_configured()
        ensure_ollama_lm_configured()

    fake_configure.assert_called_once()


# --- per-field report ---


def report_for(expected, predicted, invalid_json=0):
    return summarize_field_results(
        [field_results(expected, predicted)], invalid_json=invalid_json
    )


def test_field_report_perfect_prediction_scores_every_field_one():
    rec = record(time_of_day="night")
    report = report_for([rec], [dict(rec)])

    assert report["matched_records"] == 1
    assert all(value == 1.0 for value in report["field_accuracy"].values())
    assert report["time_of_day"]["recall_exact"] == 1.0
    assert report["time_of_day"]["false_positive_as_written"] is None  # no unstated records


def test_field_report_evening_is_wrong_as_written_but_right_as_the_app_sees_it():
    report = report_for([record(time_of_day="night")], [record(time_of_day="evening")])

    assert report["field_accuracy"]["time_of_day"] == 0.0
    assert report["time_of_day"]["recall_exact"] == 0.0
    assert report["time_of_day"]["recall_as_app_sees_it"] == 1.0


def test_field_report_counts_a_made_up_time_of_day_as_a_false_positive():
    report = report_for([record(time_of_day=None)], [record(time_of_day="morning")])

    assert report["time_of_day"]["unstated"] == 1
    assert report["time_of_day"]["false_positive_as_written"] == 1.0
    assert report["time_of_day"]["recall_exact"] is None  # no stated records


def test_field_report_a_missed_time_of_day_lowers_recall():
    report = report_for(
        [record(title="A", time_of_day="morning"), record(title="B", time_of_day="night")],
        [record(title="A", time_of_day="morning"), record(title="B", time_of_day=None)],
    )

    assert report["time_of_day"]["stated"] == 2
    assert report["time_of_day"]["recall_exact"] == 0.5


def test_field_report_scores_each_field_separately():
    report = report_for(
        [record(title="Fire Force", medium="anime", minutes=45, date="2026-01-01")],
        [record(title="Fire Force", medium="novel", minutes=45, date="2026-01-02")],
    )

    accuracy = report["field_accuracy"]
    assert accuracy["title"] == 1.0
    assert accuracy["medium"] == 0.0
    assert accuracy["minutes"] == 1.0
    assert accuracy["date"] == 0.0


def test_field_report_counts_missing_and_extra_records():
    report = report_for([record(title="A"), record(title="B")], [record(title="A")])
    assert report["missing_records"] == 1 and report["extra_records"] == 0

    report = report_for([record(title="A")], [record(title="A"), record(title="B")])
    assert report["missing_records"] == 0 and report["extra_records"] == 1


def test_field_report_counts_invalid_json_entries():
    report = summarize_field_results([], invalid_json=2)

    assert report["entries"] == 2
    assert report["invalid_json"] == 2
    assert report["matched_records"] == 0
    assert report["field_accuracy"]["title"] is None


def test_evaluate_fields_runs_the_module_and_reports_each_field():
    examples = [
        dspy.Example(
            today="2026-01-01",
            entry="Watched Fire Force for 45 minutes at night.",
            expected=[record(time_of_day="night")],
        ).with_inputs("today", "entry"),
        dspy.Example(
            today="2026-01-01", entry="second", expected=[record()]
        ).with_inputs("today", "entry"),
    ]
    lm = dspy.utils.DummyLM(
        [
            {
                "entries_json": '[{"title": "Fire Force", "medium": "anime", "minutes": 45,'
                ' "date": "2026-01-01", "time_of_day": "evening"}]'
            },
            {"entries_json": "not valid json"},
        ]
    )

    with dspy.context(lm=lm):
        report = evaluate_fields(JournalExtractor(), examples)

    assert report["entries"] == 2
    assert report["invalid_json"] == 1
    assert report["matched_records"] == 1
    assert report["time_of_day"]["recall_exact"] == 0.0
    assert report["time_of_day"]["recall_as_app_sees_it"] == 1.0


def test_field_report_the_cue_check_removes_a_made_up_time_from_the_app_view():
    report = summarize_field_results(
        [
            field_results(
                [record(time_of_day=None)],
                [record(time_of_day="morning")],
                entry_text="Watched Fire Force for 45 minutes.",
            )
        ]
    )

    tod = report["time_of_day"]
    assert tod["false_positive_as_written"] == 1.0
    assert tod["false_positive_as_app_sees_it"] == 0.0


def test_field_report_the_cue_check_keeps_a_time_the_entry_states():
    report = summarize_field_results(
        [
            field_results(
                [record(time_of_day="night")],
                [record(time_of_day="evening")],
                entry_text="Watched Fire Force for 45 minutes tonight.",
            )
        ]
    )

    assert report["time_of_day"]["recall_as_app_sees_it"] == 1.0
