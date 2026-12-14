"""Ask Llama's SQL mode: the fine-tuned model writes one SELECT statement,
and the app runs it under the guardrails from ADR 0002 (single SELECT,
read-only connection, only the immersion_event table, row limit, timeout).

The prompt must be the one the model was trained on (`baseline-v1`, see
ADR 0003), so it is built with eval.prompt rather than rewritten here.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime

import httpx

from eval import sql_safety
from eval.prompt import BASELINE, build_prompt
from src import database

OLLAMA_URL = "http://localhost:11434"
TUNED_MODEL = "japanese-sql-400"
UNANSWERABLE_MESSAGE = (
    "I can't answer that from your log. It only records title, date, "
    "duration, medium, and time of day."
)


class TextToSqlError(Exception):
    """A problem the user should see (model missing, unsafe or broken SQL)."""


@dataclass
class SqlAnswer:
    answer: str
    sql: str | None
    columns: list[str]
    rows: list[tuple]


def generate_sql(prompt: str, model: str = TUNED_MODEL, base_url: str = OLLAMA_URL) -> str:
    """Send one prompt to the local Ollama model and return its raw reply."""
    try:
        response = httpx.post(
            f"{base_url}/api/chat",
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "options": {"temperature": 0, "seed": 0, "num_predict": 512},
            },
            timeout=120,
        )
    except httpx.HTTPError as error:
        raise TextToSqlError(f"Could not reach Ollama: {error}") from error
    if response.status_code == 404:
        raise TextToSqlError(
            f"Ollama has no model named '{model}'. Create it with "
            "finetune/fuse_and_import.sh, or switch Ask Llama to Fixed tools."
        )
    try:
        response.raise_for_status()
        return response.json()["message"]["content"]
    except (httpx.HTTPError, KeyError, ValueError) as error:
        raise TextToSqlError(f"Ollama returned an unexpected reply: {error}") from error


def extract_sql(reply: str) -> str:
    """Pull the SQL out of a reply, ignoring markdown fences."""
    fenced = re.search(r"```(?:sql)?\s*(.*?)```", reply, re.DOTALL | re.IGNORECASE)
    return (fenced.group(1) if fenced else reply).strip()


def is_unanswerable(sql: str) -> bool:
    return sql.strip().upper().startswith("UNANSWERABLE")


def _display_value(value):
    if isinstance(value, float):
        return round(value, 2)
    return value


def ask_sql(
    question: str,
    today: date | None = None,
    model: str = TUNED_MODEL,
    generate=None,
    db_path=None,
) -> SqlAnswer:
    """Answer a question with model-written SQL. `generate` and `db_path`
    exist so tests can run without Ollama or the real database.
    """
    today = today or datetime.now().astimezone().date()
    generate = generate or (lambda prompt: generate_sql(prompt, model))

    reply = generate(build_prompt(question, today, BASELINE))
    sql = extract_sql(reply)
    if is_unanswerable(sql):
        return SqlAnswer(UNANSWERABLE_MESSAGE, None, [], [])

    connection = sql_safety.open_read_only(db_path or database.DB_PATH)
    try:
        # Passing today pins 'now' to the user's local date. SQLite's own
        # 'now' is UTC, which is the wrong day in the evening.
        status, result, columns = sql_safety.execute_with_columns(connection, sql, today)
    finally:
        connection.close()

    if status == sql_safety.UNSAFE:
        raise TextToSqlError(f"The query the model wrote was blocked ({result}).")
    if status == sql_safety.ERROR:
        raise TextToSqlError(f"The query the model wrote did not run ({result}).")

    rows = [tuple(_display_value(v) for v in row) for row in result]
    return SqlAnswer(_summarize(rows), sql, columns, rows)


def _summarize(rows: list[tuple]) -> str:
    if not rows:
        return "No matching entries."
    if len(rows) == 1 and len(rows[0]) == 1:
        value = rows[0][0]
        return "No matching entries." if value is None else f"Result: {value}"
    note = f" (showing the first {sql_safety.ROW_LIMIT})" if len(rows) >= sql_safety.ROW_LIMIT else ""
    return f"{len(rows)} rows{note}:"
