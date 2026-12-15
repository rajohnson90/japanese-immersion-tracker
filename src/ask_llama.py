"""Runs the Ask Llama tool-selection flow against the local Ollama model:
the model picks one of the fixed query tools in src/ask_llama_tools.py
and fills in its arguments, then this code runs the actual query
(Decision 11 in the homework 11 ADR).
"""

import json
from dataclasses import dataclass
from datetime import datetime

import dspy

from src import ask_llama_tools, ask_settings, database, text_to_sql
from src.prompt_optimization import ensure_ollama_lm_configured


@dataclass
class AskLlamaResult:
    answer: str
    tool_name: str
    arguments: dict
    # SQL mode only: the query the model wrote and what it returned.
    sql: str | None = None
    columns: list | None = None
    rows: list | None = None


class SelectImmersionQueryTool(dspy.Signature):
    """You answer questions about a personal immersion log by picking
    exactly one tool and filling in its arguments.

    Available tools:
    - hours_by_title(start, end, title): total hours logged for one
      specific title.
    - hours_by_medium(start, end, medium): total hours logged for one
      medium (novel, manga, anime, drama, film, game, other).
    - top_titles(start, end, n): the titles with the most hours logged.
    - top_mediums(start, end, n): the mediums (novel, manga, anime,
      drama, film, game, other) with the most hours logged.
    - busiest_month(start, end): the single calendar month with the
      most hours logged.
    - busiest_year(start, end): the single calendar year with the most
      hours logged.

    start and end are dates in YYYY-MM-DD format. If the question gives
    no date range, use start="0001-01-01" and end=today for the entire
    history.

    Return only a JSON object: {"tool": <tool name>, "arguments": {...}}
    """

    today: str = dspy.InputField(desc="Today's date, in YYYY-MM-DD format")
    question: str = dspy.InputField(desc="A question about a personal immersion log")
    tool_call_json: str = dspy.OutputField(
        desc="A JSON object with 'tool' and 'arguments' keys, and nothing else"
    )


class AskLlamaToolSelector(dspy.Module):
    def __init__(self):
        super().__init__()
        self.select = dspy.Predict(SelectImmersionQueryTool)

    def forward(self, today, question):
        return self.select(today=today, question=question)


_module = None


def _get_module():
    global _module
    if _module is None:
        ensure_ollama_lm_configured()
        _module = AskLlamaToolSelector()
    return _module


def _format_ranked_list(result, empty_message, capitalize=False):
    if not result:
        return empty_message
    lines = [
        f"{rank}. {label.capitalize() if capitalize else label} ({hours:.1f} hours)"
        for rank, (label, hours) in enumerate(result, start=1)
    ]
    return "\n".join(lines)


def _format_answer(tool_name, arguments, result):
    if tool_name == "hours_by_title":
        return f'You\'ve logged {result:.1f} hours on "{arguments["title"]}".'
    if tool_name == "hours_by_medium":
        return f"You've logged {result:.1f} hours of {arguments['medium']}."
    if tool_name == "top_titles":
        return _format_ranked_list(result, "No titles found for that range.")
    if tool_name == "top_mediums":
        return _format_ranked_list(
            result, "No mediums found for that range.", capitalize=True
        )
    # tool_name in {"busiest_month", "busiest_year"}: ask_llama() already
    # validates tool_name against ask_llama_tools.TOOLS before calling
    # this, so no other value can reach here.
    if result is None:
        period = "month" if tool_name == "busiest_month" else "year"
        return f"No immersion logged in that {period} range."
    label, hours = result
    return f"Your busiest period was {label}, with {hours:.1f} hours logged."


def _ask_with_sql(question: str) -> AskLlamaResult:
    answer = text_to_sql.ask_sql(question)
    return AskLlamaResult(
        answer=answer.answer,
        tool_name="sql",
        arguments={},
        sql=answer.sql,
        columns=answer.columns,
        rows=answer.rows,
    )


def ask_llama(
    question: str, today: str | None = None, mode: str = ask_settings.MODE_TOOLS
) -> AskLlamaResult:
    if mode == ask_settings.MODE_SQL:
        return _ask_with_sql(question)
    today = today or datetime.now().astimezone().date().isoformat()
    module = _get_module()
    prediction = module(today=today, question=question)

    tool_call = json.loads(prediction.tool_call_json)
    tool_name = tool_call["tool"]
    arguments = tool_call["arguments"]
    if tool_name not in ask_llama_tools.TOOLS:
        raise ValueError(f"Model picked an unknown tool: {tool_name!r}")
    tool = ask_llama_tools.TOOLS[tool_name]

    connection = database.get_connection()
    try:
        result = tool(connection, **arguments)
    finally:
        connection.close()

    answer = _format_answer(tool_name, arguments, result)
    return AskLlamaResult(answer=answer, tool_name=tool_name, arguments=arguments)
