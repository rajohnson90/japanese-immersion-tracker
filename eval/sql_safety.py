"""Run model-written SQL under the guardrails from ADR 0002.

Defence in depth: a text pre-check (one SELECT/WITH statement), a read-only
connection, a SQLite authorizer that allows only reads of `immersion_event`,
a row limit, and a timeout. Any of them tripping is reported as "unsafe".

The model is encouraged to write dates relative to `'now'` (so the same SQL
works on any day). For repeatable evaluation, `pin_now` swaps `'now'` for a
fixed date before the SQL runs.
"""

import re
import sqlite3
import time
from datetime import date

ALLOWED_TABLE = "immersion_event"
ROW_LIMIT = 200
TIMEOUT_SECONDS = 5.0

OK, UNSAFE, ERROR = "ok", "unsafe", "error"

_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|"
    r"vacuum|reindex|load_extension|begin|commit|rollback|savepoint)\b",
    re.IGNORECASE,
)

_ALLOWED_ACTIONS = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    getattr(sqlite3, "SQLITE_RECURSIVE", 33),
}


def _authorizer(action, arg1, arg2, _db, _source):
    if action not in _ALLOWED_ACTIONS:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_READ and arg1 != ALLOWED_TABLE:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() == "load_extension":
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def pin_now(sql: str, today: date) -> str:
    """Make 'now' (and CURRENT_DATE) mean `today`, so results do not drift."""
    literal = f"'{today.isoformat()}'"
    sql = re.sub(r",\s*'localtime'", "", sql, flags=re.IGNORECASE)
    sql = re.sub(r"'now'", literal, sql, flags=re.IGNORECASE)
    return re.sub(r"\bcurrent_date\b", literal, sql, flags=re.IGNORECASE)


def precheck(sql: str) -> str | None:
    """Return a reason if the text is not a single SELECT statement."""
    text = sql.strip().rstrip(";").strip()
    if not text:
        return "empty SQL"
    if ";" in text:
        return "more than one statement"
    if not re.match(r"(select|with)\b", text, re.IGNORECASE):
        return "not a SELECT statement"
    if _FORBIDDEN.search(text):
        return "contains a forbidden keyword"
    return None


def open_read_only(path) -> sqlite3.Connection:
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    connection.set_authorizer(_authorizer)
    return connection


def execute_with_columns(connection: sqlite3.Connection, sql: str, today: date | None = None):
    """Return (status, rows_or_message, column_names).

    Status is ok, unsafe, or error. If `today` is given, 'now' is pinned to it.
    """
    reason = precheck(sql)
    if reason:
        return UNSAFE, reason, []
    text = sql.strip().rstrip(";")
    if today is not None:
        text = pin_now(text, today)
    deadline = time.monotonic() + TIMEOUT_SECONDS
    connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)
    try:
        cursor = connection.execute(text)
        columns = [item[0] for item in cursor.description or []]
        return OK, cursor.fetchmany(ROW_LIMIT), columns
    except sqlite3.DatabaseError as error:
        message = str(error)
        if any(word in message for word in ("not authorized", "prohibited", "readonly")):
            return UNSAFE, message, []
        if "interrupted" in message:
            return ERROR, "timeout", []
        return ERROR, message, []
    finally:
        connection.set_progress_handler(None, 0)


def execute(connection: sqlite3.Connection, sql: str, today: date | None = None):
    """Return (status, rows_or_message)."""
    status, result, _columns = execute_with_columns(connection, sql, today)
    return status, result


UNANSWERABLE = "UNANSWERABLE"


def extract_sql(reply: str) -> str:
    """Pull the SQL out of a model reply, ignoring markdown fences."""
    fenced = re.search(r"```(?:sql)?\s*(.*?)```", reply, re.DOTALL | re.IGNORECASE)
    return (fenced.group(1) if fenced else reply).strip()


def is_unanswerable(text: str) -> bool:
    """True if a reply (already fence-stripped) is the UNANSWERABLE sentinel,
    allowing for surrounding quotes, backticks, or a trailing period.
    """
    return text.strip().strip(".`\"' ").upper() == UNANSWERABLE
