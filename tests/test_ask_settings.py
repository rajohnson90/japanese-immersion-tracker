import pytest

from src import ask_settings


@pytest.fixture(autouse=True)
def settings_file(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(ask_settings, "SETTINGS_PATH", path)
    return path


def test_defaults_to_tools_when_no_file_exists():
    assert ask_settings.get_mode() == "tools"


def test_set_mode_is_remembered():
    ask_settings.set_mode("sql")
    assert ask_settings.get_mode() == "sql"
    ask_settings.set_mode("tools")
    assert ask_settings.get_mode() == "tools"


def test_an_unknown_mode_is_rejected_and_not_saved():
    with pytest.raises(ValueError):
        ask_settings.set_mode("magic")
    assert ask_settings.get_mode() == "tools"


@pytest.mark.parametrize("text", ["not json", "[]", '{"ask_llama_mode": "magic"}', ""])
def test_a_damaged_file_falls_back_to_tools(settings_file, text):
    settings_file.write_text(text)
    assert ask_settings.get_mode() == "tools"


def test_set_mode_repairs_a_damaged_file_and_keeps_other_keys(settings_file):
    settings_file.write_text('{"other": 1}')
    ask_settings.set_mode("sql")
    assert '"other": 1' in settings_file.read_text()
    assert ask_settings.get_mode() == "sql"

    settings_file.write_text("garbage")
    ask_settings.set_mode("sql")
    assert ask_settings.get_mode() == "sql"
