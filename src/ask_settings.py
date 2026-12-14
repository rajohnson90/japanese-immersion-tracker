"""Which way Ask Llama answers questions, remembered between runs.

"tools": the model picks one of the fixed query tools (src/ask_llama.py).
"sql":   the fine-tuned model writes one SELECT statement (src/text_to_sql.py).

Stored in data/settings.json (gitignored). A missing or unreadable file
means "tools", the original behavior.
"""

import json
from pathlib import Path

MODE_TOOLS = "tools"
MODE_SQL = "sql"
MODES = (MODE_TOOLS, MODE_SQL)

SETTINGS_PATH = Path(__file__).resolve().parent.parent / "data" / "settings.json"


def get_mode() -> str:
    try:
        mode = json.loads(SETTINGS_PATH.read_text()).get("ask_llama_mode")
    except (OSError, ValueError, AttributeError):
        return MODE_TOOLS
    return mode if mode in MODES else MODE_TOOLS


def set_mode(mode: str) -> None:
    if mode not in MODES:
        raise ValueError(f"Unknown Ask Llama mode: {mode!r}")
    try:
        settings = json.loads(SETTINGS_PATH.read_text())
        if not isinstance(settings, dict):
            settings = {}
    except (OSError, ValueError):
        settings = {}
    settings["ask_llama_mode"] = mode
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(settings, indent=2) + "\n")
