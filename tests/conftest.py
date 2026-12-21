import sqlite3

import pytest

from src import ask_settings, database


@pytest.fixture(autouse=True)
def isolated_ask_settings(tmp_path, monkeypatch):
    """The Ask Llama tab reads and writes its mode from data/settings.json.
    Point it at an empty temp file for every test, so tests behave the same
    whatever mode the real app was last left in, and never overwrite it.
    """
    monkeypatch.setattr(ask_settings, "SETTINGS_PATH", tmp_path / "settings.json")


@pytest.fixture
def connection():
    """An in-memory, schema-initialized database connection. Tests that need
    seed rows on top of this can override it locally with a same-named
    fixture that takes `connection` as its argument (see
    tests/test_ask_llama_tools.py for an example).
    """
    conn = sqlite3.connect(":memory:")
    database.init_db(conn)
    yield conn
    conn.close()
