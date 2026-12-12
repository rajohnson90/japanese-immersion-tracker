"""Deterministic synthetic immersion data for the text-to-SQL evaluation.

`generate(seed, attempt)` builds one in-memory database. `build_database`
tries attempts 0, 1, 2, ... until the harness checks in `eval.checks` pass,
so the same seed always produces the same database.
"""

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from eval import checks, config

JOURNAL_ENTRY_DDL = """
CREATE TABLE IF NOT EXISTS journal_entry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    journal_text TEXT NOT NULL,
    timestamp TEXT NOT NULL
)
"""

# Titles per medium. The same series can appear under two media (a manga and
# its anime), which is realistic and exercises the medium filter.
TITLES = {
    "game": [
        "Tales of Vesperia",
        "AI: The Somnium Files",
        "AI: The Somnium Files - nirvanA Initiative",
        "Persona 5 Royal",
        "Xenoblade Chronicles 3",
        "Fire Emblem: Three Houses",
        "Ghost of Tsushima",
        "Yakuza: Like a Dragon",
        "Dragon Quest XI",
    ],
    "novel": [
        "灰と幻想のグリムガル, Vol. 3",
        "灰と幻想のグリムガル, Vol. 4",
        "灰と幻想のグリムガル, Vol. 5",
        "コンビニ人間",
        "ノルウェイの森",
        "夜は短し歩けよ乙女",
        "吾輩は猫である",
    ],
    "manga": [
        "葬送のフリーレン",
        "ダンジョン飯",
        "チェンソーマン",
        "よつばと！",
        "あかね噺",
        "ブルーピリオド",
        "薬屋のひとりごと",
    ],
    "anime": [
        "葬送のフリーレン",
        "Hell's Paradise: Jigokuraku",
        "僕のヒーローアカデミア",
        "薬屋のひとりごと",
        "SPY×FAMILY",
        "ぼっち・ざ・ろっく！",
    ],
    "drama": ["Midnight Diner", "半沢直樹", "重版出来！", "孤独のグルメ", "silent"],
    "film": [
        "千と千尋の神隠し",
        "君の名は。",
        "すずめの戸締まり",
        "おくりびと",
    ],
    "other": [
        "Nihongo con Teppei (podcast)",
        "Comprehensible Japanese (YouTube)",
        "NHK News Web Easy",
    ],
}

# Titles a seed never uses (none of these are required by checks.py).
UNUSED_TITLES = {
    202: {"game": ["Persona 5 Royal"], "novel": ["ノルウェイの森"]},
    303: {
        "game": ["Ghost of Tsushima", "Dragon Quest XI"],
        "manga": ["あかね噺", "ブルーピリオド"],
    },
}

# Share of sessions per medium. Anime is the most common, drama among the
# least, so "how much more anime than drama" has a true premise.
MEDIUM_WEIGHTS = {
    "anime": 0.28,
    "manga": 0.17,
    "novel": 0.13,
    "game": 0.17,
    "drama": 0.08,
    "film": 0.04,
    "other": 0.13,
}

# Minutes per record (one record per episode, session, or sitting).
DURATION_RANGE = {
    "anime": (22, 26),
    "drama": (42, 50),
    "film": (90, 140),
    "game": (25, 180),
    "manga": (10, 60),
    "novel": (15, 90),
    "other": (10, 40),
}

# morning, afternoon, night weights per medium.
TIME_OF_DAY_WEIGHTS = {
    "game": (0.15, 0.25, 0.60),
    "anime": (0.10, 0.25, 0.65),
    "drama": (0.05, 0.25, 0.70),
    "film": (0.05, 0.30, 0.65),
    "manga": (0.30, 0.30, 0.40),
    "novel": (0.30, 0.20, 0.50),
    "other": (0.45, 0.35, 0.20),
}

ACTIVE_DAY_PROBABILITY = 0.72
NULL_TITLE_PROBABILITY = 0.10
NULL_TIME_OF_DAY_PROBABILITY = 0.12


def _new_database() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.executescript(config.SCHEMA_PATH.read_text())
    connection.execute(JOURNAL_ENTRY_DDL)
    return connection


def _pick_time_of_day(rng: random.Random, medium: str):
    if rng.random() < NULL_TIME_OF_DAY_PROBABILITY:
        return None
    return rng.choices(config.TIME_OF_DAY, TIME_OF_DAY_WEIGHTS[medium])[0]


def _make_records(rng, medium, title_weights):
    """One session: a title and one or more records (episodes) for it."""
    titles = TITLES[medium]
    title = None
    if rng.random() >= NULL_TITLE_PROBABILITY:
        title = rng.choices(titles, title_weights[medium])[0]
    count = rng.randint(1, 3) if medium in ("anime", "drama") else 1
    low, high = DURATION_RANGE[medium]
    return [
        (title, rng.randint(low, high), _pick_time_of_day(rng, medium))
        for _ in range(count)
    ]


def _insert_day(connection, day: date, records):
    """Insert one journal entry and its events for a day."""
    cursor = connection.execute(
        "INSERT INTO journal_entry (journal_text, timestamp) VALUES (?, ?)",
        (f"Synthetic journal entry for {day.isoformat()}.", day.isoformat()),
    )
    entry_id = cursor.lastrowid
    connection.executemany(
        "INSERT INTO immersion_event "
        "(journal_entry_id, title, timestamp, time_of_day, duration, medium) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [
            (entry_id, title, day.isoformat(), time_of_day, duration, medium)
            for medium, title, duration, time_of_day in records
        ],
    )


def generate(seed: int, attempt: int = 0) -> sqlite3.Connection:
    """Build one candidate database. Checks are applied by the caller."""
    rng = random.Random(seed * 100_000 + attempt)
    # Each seed favours different titles, so totals and rankings differ.
    title_weights = {
        medium: [rng.uniform(0.3, 3.0) for _ in titles]
        for medium, titles in TITLES.items()
    }
    # Some titles are never used in some seeds, so "how many different titles"
    # questions have different answers per database.
    for medium, unused in UNUSED_TITLES.get(seed, {}).items():
        for index, title in enumerate(TITLES[medium]):
            if title in unused:
                title_weights[medium][index] = 0.0
    mediums = list(config.MEDIUMS)
    weights = [MEDIUM_WEIGHTS[m] for m in mediums]

    connection = _new_database()
    day = config.DATA_START
    while day < config.PINNED_TODAY:
        if day not in config.CLEAR_DAYS and rng.random() < ACTIVE_DAY_PROBABILITY:
            sessions = rng.choices([1, 2, 3], [0.5, 0.35, 0.15])[0]
            records = []
            for _ in range(sessions):
                medium = rng.choices(mediums, weights)[0]
                for title, duration, time_of_day in _make_records(
                    rng, medium, title_weights
                ):
                    records.append((medium, title, duration, time_of_day))
            _insert_day(connection, day, records)
        day += timedelta(days=1)

    _add_anchor_events(connection, rng, title_weights)
    connection.commit()
    return connection


def _add_anchor_events(connection, rng, title_weights):
    """Make sure every anchor date has a qualifying event with a title."""
    for day, allowed in config.ANCHORS:
        allowed = allowed or config.MEDIUMS
        placeholders = ",".join("?" for _ in allowed)
        existing = connection.execute(
            "SELECT COUNT(*) FROM immersion_event "
            f"WHERE timestamp = ? AND medium IN ({placeholders})",
            (day.isoformat(), *allowed),
        ).fetchone()[0]
        if existing:
            continue
        medium = rng.choice([m for m in allowed if m != "other"])
        title = rng.choices(TITLES[medium], title_weights[medium])[0]
        low, high = DURATION_RANGE[medium]
        _insert_day(
            connection,
            day,
            [(medium, title, rng.randint(low, high), _pick_time_of_day(rng, medium))],
        )


def build_database(seed: int, path: Path):
    """Write the first attempt for `seed` that passes every check.

    Returns the attempt number used. Raises RuntimeError if none passes.
    """
    last_problems = []
    for attempt in range(config.MAX_ATTEMPTS):
        connection = generate(seed, attempt)
        last_problems = checks.check_database(connection)
        if not last_problems:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                path.unlink()
            target = sqlite3.connect(path)
            connection.backup(target)
            target.close()
            connection.close()
            return attempt
        connection.close()
    raise RuntimeError(
        f"seed {seed}: no attempt passed in {config.MAX_ATTEMPTS} tries; "
        f"last problems: {last_problems}"
    )
