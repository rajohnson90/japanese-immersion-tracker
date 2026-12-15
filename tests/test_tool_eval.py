"""The Fixed tools evaluation (eval/run_tools.py, eval/tool_questions.py)."""

import json
from collections import Counter

import pytest

from eval import run_tools
from eval.tool_questions import QUESTIONS
from src import ask_llama_tools


@pytest.fixture(scope="module")
def connections(tmp_path_factory):
    return run_tools.build_connections(tmp_path_factory.mktemp("tool_eval"))


def reply(tool, arguments):
    return json.dumps({"tool": tool, "arguments": arguments})


def entry_for(tool, index=0):
    return [e for e in QUESTIONS if e[1] == tool][index]


def is_empty(value):
    return value in (0, None, []) or (isinstance(value, float) and value == 0.0)


# --- the question set ---


def test_the_set_covers_every_tool_equally():
    counts = Counter(tool for _n, tool, _q, _a in QUESTIONS)
    assert set(counts) == set(ask_llama_tools.TOOLS)
    assert set(counts.values()) == {6}


def test_numbers_are_sequential_and_questions_are_unique():
    assert [e[0] for e in QUESTIONS] == list(range(1, len(QUESTIONS) + 1))
    questions = [e[2] for e in QUESTIONS]
    assert len(set(questions)) == len(questions)


def test_every_gold_call_runs_and_has_a_real_answer_on_every_database(connections):
    for _number, tool, question, arguments in QUESTIONS:
        results = run_tools.run_tool(connections, tool, arguments)
        for seed, value in results.items():
            assert not is_empty(value), (question, seed, value)


def test_gold_answers_are_not_the_same_on_all_databases_for_title_and_ranking_tools(
    connections,
):
    """A wrong title or count must be able to change the answer."""
    for _number, tool, question, arguments in QUESTIONS:
        if tool in ("busiest_year", "busiest_month"):
            continue
        values = list(run_tools.run_tool(connections, tool, arguments).values())
        assert not all(
            run_tools.results_match(values[0], other) for other in values[1:]
        ), question


# --- scoring ---


def test_a_perfect_model_scores_every_question_correct(connections):
    for entry in QUESTIONS:
        result = run_tools.evaluate(entry, reply(entry[1], entry[3]), connections)
        assert result["outcome"] == run_tools.CORRECT, entry[2]


def test_a_different_date_range_with_the_same_data_still_counts(connections):
    number, tool, question, arguments = entry_for("hours_by_medium")
    # "this year": ending today instead of Dec 31 covers the same data.
    assert arguments["end"] == "2026-12-31"
    result = run_tools.evaluate(
        (number, tool, question, arguments),
        reply(tool, {**arguments, "end": "2026-12-16"}),
        connections,
    )

    assert result["outcome"] == run_tools.CORRECT


def test_the_wrong_tool_is_wrong_tool(connections):
    entry = entry_for("top_titles")
    result = run_tools.evaluate(entry, reply("top_mediums", entry[3]), connections)

    assert result["outcome"] == run_tools.WRONG_TOOL


def test_right_tool_with_the_wrong_title_is_wrong_arguments(connections):
    entry = entry_for("hours_by_title")
    other = {**entry[3], "title": "ダンジョン飯"}
    result = run_tools.evaluate(entry, reply(entry[1], other), connections)

    assert result["outcome"] == run_tools.WRONG_ARGUMENTS
    assert set(result["detail"]) == {"101", "202", "303"}


def test_right_tool_with_the_wrong_dates_is_wrong_arguments(connections):
    entry = entry_for("hours_by_medium")
    wrong = {**entry[3], "start": "2025-01-01", "end": "2025-03-31"}
    result = run_tools.evaluate(entry, reply(entry[1], wrong), connections)

    assert result["outcome"] == run_tools.WRONG_ARGUMENTS


def test_right_tool_with_the_wrong_count_is_wrong_arguments(connections):
    entry = entry_for("top_titles")
    result = run_tools.evaluate(
        entry, reply(entry[1], {**entry[3], "n": entry[3]["n"] + 1}), connections
    )

    assert result["outcome"] == run_tools.WRONG_ARGUMENTS


@pytest.mark.parametrize(
    "raw",
    [
        "not json at all",
        "[1, 2]",
        '{"tool": "top_titles"}',
        '{"arguments": {}}',
        '{"tool": "drop_table", "arguments": {}}',
        '{"tool": "top_titles", "arguments": "n=3"}',
        '{"tool": "top_titles", "arguments": {"start": "2026-01-01", "end": "2026-12-31"}}',
        '{"tool": "top_titles", "arguments": {"first": 1, "last": 2, "n": 3}}',
    ],
)
def test_malformed_or_impossible_calls_are_unrunnable(connections, raw):
    result = run_tools.evaluate(entry_for("top_titles"), raw, connections)

    assert result["outcome"] == run_tools.UNRUNNABLE
    assert result["detail"]


def test_summarize_reports_accuracy_tool_accuracy_and_per_tool_counts(connections):
    top = entry_for("top_titles")
    medium = entry_for("hours_by_medium")
    results = [
        run_tools.evaluate(top, reply(top[1], top[3]), connections),
        run_tools.evaluate(top, reply("top_mediums", top[3]), connections),
        run_tools.evaluate(medium, "garbage", connections),
        run_tools.evaluate(
            medium, reply(medium[1], {**medium[3], "medium": "novel"}), connections
        ),
    ]

    summary = run_tools.summarize(results)

    assert summary["questions"] == 4
    assert summary["accuracy"] == 0.25
    assert summary["tool_accuracy"] == 0.5
    assert summary["outcomes"] == {
        "correct": 1,
        "wrong_tool": 1,
        "unrunnable": 1,
        "wrong_arguments": 1,
    }
    assert summary["by_tool"]["top_titles"] == (1, 2)
    assert summary["by_tool"]["hours_by_medium"] == (0, 2)


def test_results_match_handles_numbers_lists_and_none():
    assert run_tools.results_match(1.0, 1.04)
    assert not run_tools.results_match(1.0, 1.2)
    assert run_tools.results_match([("a", 1.0)], [("a", 1.01)])
    assert not run_tools.results_match([("a", 1.0)], [("b", 1.0)])
    assert not run_tools.results_match([("a", 1.0)], [("a", 1.0), ("b", 2.0)])
    assert run_tools.results_match(None, None)
    assert not run_tools.results_match(None, ("2026-01", 1.0))


def test_the_markdown_report_lists_every_question(connections):
    results = [
        run_tools.evaluate(e, reply(e[1], e[3]), connections) for e in QUESTIONS[:3]
    ]

    text = run_tools.render_markdown("demo", {"model": "m"}, results)

    assert "### demo" in text
    assert "3/3 (100.0%)" in text
    assert text.count("| correct |") == 3
