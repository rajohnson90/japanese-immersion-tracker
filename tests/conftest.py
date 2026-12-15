import pytest

from src import ask_settings


@pytest.fixture(autouse=True)
def isolated_ask_settings(tmp_path, monkeypatch):
    """The Ask Llama tab reads and writes its mode from data/settings.json.
    Point it at an empty temp file for every test, so tests behave the same
    whatever mode the real app was last left in, and never overwrite it.
    """
    monkeypatch.setattr(ask_settings, "SETTINGS_PATH", tmp_path / "settings.json")
