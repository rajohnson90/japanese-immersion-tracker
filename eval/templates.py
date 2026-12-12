"""Question templates for the generated text-to-SQL dataset.

Each template builds one *instance*: a gold SQL query plus a pool of wording
patterns. The SQL is produced by code from the same conventions as
eval/gold_queries.py (dates relative to 'now', NULL titles excluded, and so on),
so it is correct by construction and is then verified by execution
(eval/build_dataset.py). Wordings are patterns with slots such as {period} or
{things}; each slot has several surface forms, and light noise (lowercase,
missing punctuation, typos) mimics casual typing.

Nothing here is copied from eval/seed_questions.md: media, periods, and
wordings are sampled independently, so the 42 seed questions stay a separate
test set.
"""

import random
import re
from dataclasses import dataclass, field

from eval.gold_queries import (
    LAST_WEEK,
    READING,
    THIS_YEAR,
    TODAY,
    UNANSWERABLE,
    WEEKDAY_NAME,
    YEAR_NOW,
    months,
    span,
)

# ---------------------------------------------------------------- vocabulary


@dataclass(frozen=True)
class Spec:
    """A medium (or group of media) and the words people use for it."""

    key: str
    sql: str  # WHERE condition, or "" for every medium
    nouns: tuple  # mass noun: "hours of ___", "time on ___"
    things: tuple  # countable plural: "how many different ___"
    acts: tuple  # gerund phrase: "spend ___"
    base: str  # "what did I ___ the most"
    past: str  # "the things I ___"
    sing: tuple  # "my favourite ___"


SPECS = {
    "anime": Spec("anime", "medium = 'anime'", ("anime",), ("anime",),
                  ("watching anime",), "watch", "watched", ("anime",)),
    "drama": Spec("drama", "medium = 'drama'", ("drama", "dramas"), ("dramas",),
                  ("watching dramas", "watching drama"), "watch", "watched", ("drama",)),
    "film": Spec("film", "medium = 'film'", ("movies", "films"), ("movies", "films"),
                 ("watching movies", "watching films"), "watch", "watched", ("movie", "film")),
    "game": Spec("game", "medium = 'game'", ("video games", "gaming"), ("games", "video games"),
                 ("playing video games", "playing games", "gaming"), "play", "played", ("game",)),
    "manga": Spec("manga", "medium = 'manga'", ("manga",), ("manga",),
                  ("reading manga",), "read", "read", ("manga",)),
    "novel": Spec("novel", "medium = 'novel'", ("novels", "books"), ("novels", "books"),
                  ("reading novels", "reading books"), "read", "read", ("novel", "book")),
    "reading": Spec("reading", READING, ("reading",), ("books and manga",),
                    ("reading",), "read", "read", ("book or manga",)),
    "other": Spec("other", "medium = 'other'", ("podcasts and YouTube",),
                  ("podcasts and videos",), ("listening to podcasts and YouTube",),
                  "listen to", "listened to", ("podcast or video",)),
    "any": Spec("any", "", ("immersion",), ("things", "titles"), ("immersing",),
                "immerse in", "immersed in", ("thing",)),
}
SINGLE = ("anime", "drama", "film", "game", "manga", "novel", "other")
EVERY = tuple(SPECS)
MEDIA_ONLY = tuple(k for k in SPECS if k != "any")

MONTHS = (
    ("01", ("January", "Jan", "january")),
    ("02", ("February", "Feb", "february")),
    ("03", ("March", "Mar", "march")),
    ("04", ("April", "Apr", "april")),
    ("05", ("May", "may")),
    ("06", ("June", "Jun", "june")),
    ("07", ("July", "Jul", "july")),
    ("08", ("August", "Aug", "august")),
    ("09", ("September", "Sept", "Sep", "september")),
    ("10", ("October", "Oct", "october")),
    ("11", ("November", "Nov", "november")),
    ("12", ("December", "Dec", "december")),
)

# (display name, fragment used in LIKE). The fragment is typed the same way in
# the question and the SQL, as a user would.
TITLE_FRAGMENTS = (
    "Persona 5", "Xenoblade", "Fire Emblem", "Ghost of Tsushima", "Yakuza",
    "Dragon Quest", "nirvana initiative", "コンビニ人間", "ノルウェイの森",
    "夜は短し歩けよ乙女", "吾輩は猫である", "グリムガル", "Vol. 5", "フリーレン",
    "チェンソーマン", "ダンジョン飯", "よつばと", "あかね噺", "ブルーピリオド",
    "薬屋のひとりごと", "ヒーローアカデミア", "SPY", "ぼっち", "Jigokuraku",
    "Midnight Diner", "半沢直樹", "重版出来", "孤独のグルメ", "silent",
    "千と千尋", "君の名は", "すずめの戸締まり", "おくりびと", "Teppei",
    "Comprehensible Japanese", "NHK News",
)

TIME_OF_DAY = {
    "morning": ("in the morning", "during the morning"),
    "afternoon": ("in the afternoon", "during the afternoon"),
    "night": ("at night", "late at night"),
}

# ------------------------------------------------------------------- periods


@dataclass
class Period:
    texts: tuple  # alternative phrasings ("" for no period)
    clause: str  # SQL condition, or "" for all time


def _where(*parts):
    parts = [p for p in parts if p]
    return (" WHERE " + " AND ".join(parts)) if parts else ""


def per_all(rng):
    return Period(("",), "")


def per_this_year(rng):
    return Period(("this year",), THIS_YEAR)


def per_last_year(rng):
    return Period(
        ("last year",),
        "strftime('%Y', timestamp) = strftime('%Y', 'now', '-1 year')",
    )


def per_month(rng):
    mm, names = rng.choice(MONTHS)
    return Period(tuple(f"in {n}" for n in names), months(mm, mm))


def per_month_range(rng):
    i = rng.randint(0, 10)
    j = rng.randint(i + 1, min(i + 5, 11))
    (m1, names1), (m2, names2) = MONTHS[i], MONTHS[j]
    a, b = rng.choice(names1), rng.choice(names2)
    return Period(
        (f"from {a} to {b}", f"{a} through {b}", f"between {a} and {b}"),
        months(m1, m2),
    )


def per_season(rng):
    name, first, last, texts = rng.choice(
        (
            ("spring", "03", "05", ("this spring", "over the spring")),
            ("summer", "06", "08", ("this summer", "over the summer")),
            ("fall", "09", "11", ("this fall", "this autumn")),
        )
    )
    return Period(texts, months(first, last))


def per_past_days(rng):
    n = rng.choice((7, 10, 14, 21, 30, 45, 60, 90))
    return Period(
        (f"in the past {n} days", f"in the last {n} days", f"over the past {n} days"),
        f"timestamp BETWEEN date('now', '-{n} days') AND {TODAY}",
    )


def per_last_months(rng):
    n = rng.choice((2, 3, 4, 6))
    return Period(
        (f"in the last {n} months", f"over the past {n} months"),
        f"timestamp BETWEEN date('now', '-{n} months') AND {TODAY}",
    )


def per_last_week(rng):
    return Period(("last week",), LAST_WEEK)


def per_last_month(rng):
    return Period(
        ("last month",),
        "timestamp BETWEEN date('now', 'start of month', '-1 month') "
        "AND date('now', 'start of month', '-1 day')",
    )


def per_this_month(rng):
    return Period(
        ("this month",),
        "timestamp BETWEEN date('now', 'start of month') "
        "AND date('now', 'start of month', '+1 month', '-1 day')",
    )


def per_since_last_month(rng):
    return Period(
        ("since the start of last month",),
        f"timestamp BETWEEN date('now', 'start of month', '-1 month') AND {TODAY}",
    )


def _day(rng, month_index=None):
    i = rng.randint(0, 10) if month_index is None else month_index
    mm, names = MONTHS[i]
    return mm, rng.choice(names), rng.randint(1, 28)


def _ordinal(day: int) -> str:
    if 10 <= day % 100 <= 20:
        return f"{day}th"
    return f"{day}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(day % 10, 'th') }"


def per_since_date(rng):
    mm, name, day = _day(rng)
    return Period(
        (f"since {name} {day}", f"since {name} {_ordinal(day)}"),
        f"timestamp BETWEEN {YEAR_NOW} || '-{mm}-{day:02d}' AND {TODAY}",
    )


def _range_days(rng, same_month: bool):
    d1 = rng.randint(1, 20)
    d2 = rng.randint(d1 + 3, 28) if same_month else rng.randint(1, 28)
    return d1, d2


def per_date_range(rng):
    i = rng.randint(0, 9)
    j = rng.choice((i, i + 1, i + 2))
    (m1, names1), (m2, names2) = MONTHS[i], MONTHS[j]
    n1, n2 = rng.choice(names1), rng.choice(names2)
    d1, d2 = _range_days(rng, i == j)
    return Period(
        (f"from {n1} {d1} to {n2} {d2}", f"between {n1} {d1} and {n2} {d2}",
         f"{n1} {d1} to {n2} {d2}"),
        span(f"{m1}-{d1:02d}", f"{m2}-{d2:02d}"),
    )


def per_year_range(rng):
    i = rng.randint(0, 9)
    j = rng.choice((i, i + 1))
    (m1, names1), (m2, names2) = MONTHS[i], MONTHS[j]
    n1, n2 = rng.choice(names1), rng.choice(names2)
    d1, d2 = _range_days(rng, i == j)
    return Period(
        (f"from {n1} {d1}, 2025 to {n2} {d2}, 2025",
         f"between {n1} {d1}, 2025 and {n2} {d2}, 2025"),
        f"timestamp BETWEEN '2025-{m1}-{d1:02d}' AND '2025-{m2}-{d2:02d}'",
    )


ANY_PERIOD = (
    per_this_year, per_month, per_month_range, per_season, per_past_days,
    per_last_months, per_last_week, per_last_month, per_this_month,
    per_since_date, per_date_range,
)
COUNT_PERIODS = ANY_PERIOD + (per_all,)
TITLE_PERIODS = (per_all, per_all, per_all, per_this_year, per_month,
                 per_month_range, per_past_days)
RANK_PERIODS = (
    per_this_year, per_month_range, per_season, per_past_days, per_last_months,
    per_since_date, per_last_month, per_date_range, per_all, per_all,
)
LIST_PERIODS = (
    per_date_range, per_date_range, per_month_range, per_month, per_past_days,
    per_last_week, per_last_month, per_since_date, per_last_months,
    per_year_range, per_since_last_month,
)
COMPARE_PERIODS = (
    per_this_year, per_all, per_month_range, per_season, per_last_months, per_last_year,
)
HABIT_PERIODS = (per_all, per_all, per_this_year, per_last_months)

# ----------------------------------------------------------------- instances


@dataclass
class Instance:
    base_sql: str  # the query without LIMIT
    wordings: tuple = ()
    slots: dict = field(default_factory=dict)  # slot name -> surface forms
    limit: int | None = None
    ordered: bool = False
    label_only_ok: bool = False
    no_data: bool = False
    tie_check: int | None = None  # rank n whose value must differ from n + 1
    expect_rows: int | None = None  # exact row count required
    positive: bool = False  # the single number returned must be > 0
    key: str = ""  # uniqueness key; defaults to the SQL

    @property
    def sql(self) -> str:
        return self.base_sql + (f" LIMIT {self.limit}" if self.limit else "")


@dataclass(frozen=True)
class Template:
    type_id: str
    group: str
    build: object
    unseen: bool = False


def _pick(rng, options):
    return rng.choice(options)


def _spec(rng, keys=EVERY):
    return SPECS[rng.choice(keys)]


def _number_forms(n):
    words = {2: "two", 3: "three", 4: "four", 5: "five"}
    return (str(n), words[n])


# ------------------------------------------------------------------ templates


def t_total(rng):
    spec, period = _spec(rng), _pick(rng, COUNT_PERIODS)(rng)
    hours = rng.random() < 0.4
    expr = "SUM(duration) / 60.0" if hours else "SUM(duration)"
    sql = f"SELECT {expr} FROM immersion_event" + _where(spec.sql, period.clause)
    patterns = (
        ("Hours of {noun} {period}",
         "How many hours did I spend {act} {period}?",
         "total hours {act} {period}",
         "How many hours of {noun} did I log {period}?",
         "hrs of {noun} {period}")
        if hours else
        ("How much time did I spend {act} {period}?",
         "Total minutes of {noun} {period}",
         "how long did i spend {act} {period}",
         "Minutes spent {act} {period}?",
         "How many minutes of {noun} did I log {period}?")
    )
    return Instance(sql, patterns, {"noun": spec.nouns, "act": spec.acts, "period": period.texts})


def _title_instance(rng, select, patterns, periods=TITLE_PERIODS, extra=""):
    fragment = _pick(rng, TITLE_FRAGMENTS)
    period = _pick(rng, periods)(rng)
    sql = f"SELECT {select} FROM immersion_event" + _where(
        f"title LIKE '%{fragment}%'", period.clause
    )
    return Instance(sql, patterns, {"title": (fragment,), "period": period.texts})


def t_total_title(rng):
    hours = rng.random() < 0.25
    select = "SUM(duration) / 60.0" if hours else "SUM(duration)"
    patterns = (
        ("How many hours did I spend on {title} {period}?",
         "Hours on {title} {period}",
         "total hours of {title} {period}")
        if hours else
        ("How much time did I spend on {title} {period}?",
         "Total time on {title} {period}",
         "how long have I spent on {title} {period}",
         "How many minutes of {title} {period}?")
    )
    return _title_instance(rng, select, patterns)


def t_days_title(rng):
    return _title_instance(
        rng, "COUNT(DISTINCT timestamp)",
        ("How many days did I spend on {title} {period}?",
         "Number of days with {title} {period}",
         "On how many days did I do {title} {period}?",
         "days spent on {title} {period}"),
    )


def t_sessions_title(rng):
    return _title_instance(
        rng, "COUNT(*)",
        ("How many sessions of {title} have I logged {period}?",
         "Number of {title} entries {period}",
         "How many times did I log {title} {period}?",
         "count of {title} records {period}"),
    )


def t_first_last(rng):
    fragment = _pick(rng, TITLE_FRAGMENTS)
    last = rng.random() < 0.5
    func = "MAX" if last else "MIN"
    sql = f"SELECT {func}(timestamp) FROM immersion_event WHERE title LIKE '%{fragment}%'"
    patterns = (
        ("When was the last time I logged {title}?",
         "most recent date for {title}",
         "When did I last spend time on {title}?",
         "What day did I last do {title}?")
        if last else
        ("When did I first log {title}?",
         "What's the earliest date I logged {title}?",
         "first day I did {title}",
         "When did I first spend time on {title}?")
    )
    return Instance(sql, patterns, {"title": (fragment,)})


def t_top_titles(rng):
    spec, period = _spec(rng), _pick(rng, RANK_PERIODS)(rng)
    n = rng.choice((2, 3, 4, 5))
    sql = (
        "SELECT title, SUM(duration) FROM immersion_event"
        + _where(spec.sql, "title IS NOT NULL", period.clause)
        + " GROUP BY title ORDER BY SUM(duration) DESC"
    )
    patterns = (
        "Top {n} {things} {period}",
        "Which {n} {things} did I spend the most time on {period}?",
        "my top {n} {things} {period}",
        "The {n} {things} I spent the most time on {period}",
        "What are my {n} most-used {things} {period}?",
    )
    return Instance(sql, patterns,
                    {"n": _number_forms(n), "things": spec.things, "period": period.texts},
                    limit=n, ordered=True, tie_check=n)


def t_top_title(rng):
    spec, period = _spec(rng), _pick(rng, RANK_PERIODS)(rng)
    sql = (
        "SELECT title, SUM(duration) FROM immersion_event"
        + _where(spec.sql, "title IS NOT NULL", period.clause)
        + " GROUP BY title ORDER BY SUM(duration) DESC"
    )
    patterns = (
        "What did I {base} the most {period}?",
        "Which {sing} did I spend the most time on {period}?",
        "what was my number one {sing} {period}",
        "Top {sing} by time {period}",
    )
    return Instance(sql, patterns,
                    {"base": (spec.base,), "sing": spec.sing, "period": period.texts},
                    limit=1, ordered=True, label_only_ok=True, tie_check=1)


def t_top_media(rng):
    period = _pick(rng, (per_all, per_this_year, per_month_range, per_last_months, per_season))(rng)
    n = rng.choice((2, 3, 4))
    kind = rng.choice(("hours", "days", "minutes"))
    expr = {"hours": "SUM(duration) / 60.0", "days": "COUNT(DISTINCT timestamp)",
            "minutes": "SUM(duration)"}[kind]
    order = "COUNT(DISTINCT timestamp)" if kind == "days" else "SUM(duration)"
    sql = (
        f"SELECT medium, {expr} FROM immersion_event" + _where(period.clause)
        + f" GROUP BY medium ORDER BY {order} DESC"
    )
    # "time" alone means minutes, so the hours wording must say hours.
    measure = {"hours": ("hours", "number of hours"),
               "days": ("days spent immersing", "number of days"),
               "minutes": ("minutes", "time")}[kind]
    patterns = (
        "Top {n} media by {measure} {period}",
        "My {n} biggest media types by {measure} {period}",
        "Which {n} types of media rank highest by {measure} {period}?",
        "top {n} kinds of media by {measure} {period}",
    )
    return Instance(sql, patterns,
                    {"n": _number_forms(n), "measure": measure, "period": period.texts},
                    limit=n, ordered=True, tie_check=n)


def t_distinct_titles(rng):
    spec, period = _spec(rng), _pick(rng, COUNT_PERIODS)(rng)
    sql = "SELECT COUNT(DISTINCT title) FROM immersion_event" + _where(
        spec.sql, "title IS NOT NULL", period.clause
    )
    patterns = (
        "How many different {things} did I {base} {period}?",
        "Number of unique {things} {period}",
        "How many distinct {things} {period}?",
        "amt of different {things} {period}",
    )
    return Instance(sql, patterns,
                    {"things": spec.things, "base": (spec.base,), "period": period.texts})


def t_days(rng):
    spec, period = _spec(rng), _pick(rng, COUNT_PERIODS)(rng)
    sql = "SELECT COUNT(DISTINCT timestamp) FROM immersion_event" + _where(
        spec.sql, period.clause
    )
    patterns = (
        "How many days did I spend {act} {period}?",
        "Number of days {act} {period}",
        "Days spent {act} {period}",
        "how many days of {noun} {period}",
        "On how many days did I do {noun} {period}?",
    )
    return Instance(sql, patterns, {"act": spec.acts, "noun": spec.nouns, "period": period.texts})


def t_sessions(rng):
    spec, period = _spec(rng, MEDIA_ONLY), _pick(rng, COUNT_PERIODS)(rng)
    sql = "SELECT COUNT(*) FROM immersion_event" + _where(spec.sql, period.clause)
    patterns = (
        "How many {noun} entries did I log {period}?",
        "Number of {noun} sessions {period}",
        "count of {noun} records {period}",
        "How many separate {noun} sessions {period}?",
    )
    return Instance(sql, patterns, {"noun": spec.nouns, "period": period.texts})


def t_missing_title(rng):
    spec, period = _spec(rng), _pick(rng, COUNT_PERIODS)(rng)
    sql = "SELECT COUNT(*) FROM immersion_event" + _where(
        spec.sql, "title IS NULL", period.clause
    )
    patterns = (
        "How many {noun} entries are missing a title {period}?",
        "How many of my {noun} sessions have no title {period}?",
        "Number of untitled {noun} entries {period}",
        "count {noun} records without a title {period}",
    )
    return Instance(sql, patterns, {"noun": spec.nouns, "period": period.texts})


def t_list_titles(rng):
    spec, period = _spec(rng), _pick(rng, LIST_PERIODS)(rng)
    sql = "SELECT DISTINCT title FROM immersion_event" + _where(
        spec.sql, "title IS NOT NULL", period.clause
    )
    patterns = (
        "What {things} did I {base} {period}?",
        "Which {things} did I {base} {period}?",
        "List the {things} I {past} {period}",
        "what {things} have I {past} {period}",
    )
    return Instance(sql, patterns,
                    {"things": spec.things, "base": (spec.base,), "past": (spec.past,),
                     "period": period.texts})


def t_busiest_day(rng):
    spec, period = _spec(rng), _pick(rng, RANK_PERIODS)(rng)
    sql = (
        "SELECT timestamp, SUM(duration) FROM immersion_event"
        + _where(spec.sql, period.clause)
        + " GROUP BY timestamp ORDER BY SUM(duration) DESC"
    )
    patterns = (
        "Which day did I spend the most time {act} {period}?",
        "On what day did I do the most {noun} {period}?",
        "What was my biggest day for {noun} {period}?",
    )
    return Instance(sql, patterns, {"act": spec.acts, "noun": spec.nouns, "period": period.texts},
                    limit=1, ordered=True, label_only_ok=True, tie_check=1)


def t_best_time_of_day(rng):
    spec, period = _spec(rng), _pick(rng, HABIT_PERIODS)(rng)
    sql = (
        "SELECT time_of_day, SUM(duration) FROM immersion_event"
        + _where(spec.sql, "time_of_day IS NOT NULL", period.clause)
        + " GROUP BY time_of_day ORDER BY SUM(duration) DESC"
    )
    patterns = (
        "What time of day do I spend the most time {act} {period}?",
        "When am I most likely to be {act}?",
        "Best time of day for {act}",
        "morning, afternoon, or night: when do I do the most {noun} {period}?",
    )
    return Instance(sql, patterns, {"act": spec.acts, "noun": spec.nouns, "period": period.texts},
                    limit=1, ordered=True, label_only_ok=True, tie_check=1)


def t_weekday(rng):
    spec, period = _spec(rng), _pick(rng, HABIT_PERIODS)(rng)
    most = rng.random() < 0.5
    sql = (
        f"SELECT {WEEKDAY_NAME} AS weekday, SUM(duration) FROM immersion_event"
        + _where(spec.sql, period.clause)
        + f" GROUP BY strftime('%w', timestamp) ORDER BY SUM(duration) {'DESC' if most else 'ASC'}"
    )
    patterns = (
        ("What day of the week do I spend the most time {act} {period}?",
         "Best day of the week for {act} {period}",
         "Which weekday has the most {noun} {period}?")
        if most else
        ("What day of the week am I {act} the least {period}?",
         "Which weekday has the least {noun} {period}?",
         "Worst day of the week for {act} {period}")
    )
    return Instance(sql, patterns, {"act": spec.acts, "noun": spec.nouns, "period": period.texts},
                    limit=1, ordered=True, label_only_ok=True, tie_check=1, expect_rows=7)


def t_time_of_day_total(rng):
    spec, period = _spec(rng), _pick(rng, HABIT_PERIODS)(rng)
    tod = rng.choice(tuple(TIME_OF_DAY))
    sql = "SELECT SUM(duration) FROM immersion_event" + _where(
        spec.sql, f"time_of_day = '{tod}'", period.clause
    )
    patterns = (
        "How much time do I spend {act} {tod} {period}?",
        "Total minutes of {noun} {tod} {period}",
        "how long did I spend {act} {tod} {period}",
    )
    return Instance(sql, patterns,
                    {"act": spec.acts, "noun": spec.nouns, "tod": TIME_OF_DAY[tod],
                     "period": period.texts})


def _two_media(rng):
    a, b = rng.sample(SINGLE, 2)
    return SPECS[a], SPECS[b]


def t_compare_time(rng):
    a, b = _two_media(rng)
    period = _pick(rng, COMPARE_PERIODS)(rng)
    sql = (
        "SELECT medium, SUM(duration) FROM immersion_event"
        + _where(f"medium IN ('{a.key}', '{b.key}')", period.clause)
        + " GROUP BY medium"
    )
    patterns = (
        "Amount of time on {an} vs {bn} {period}",
        "Did I spend more time on {an} or {bn} {period}?",
        "Compare my {an} and {bn} time {period}",
        "how much {an} versus {bn} {period}",
    )
    return Instance(sql, patterns,
                    {"an": a.nouns, "bn": b.nouns, "period": period.texts}, expect_rows=2)


def t_compare_days(rng):
    a, b = _two_media(rng)
    period = _pick(rng, COMPARE_PERIODS)(rng)
    sql = (
        "SELECT medium, COUNT(DISTINCT timestamp) FROM immersion_event"
        + _where(f"medium IN ('{a.key}', '{b.key}')", period.clause)
        + " GROUP BY medium"
    )
    patterns = (
        "Did I spend more days on {an} or {bn} {period}?",
        "Days of {an} vs days of {bn} {period}",
        "Which did I do on more days {period}, {an} or {bn}?",
    )
    return Instance(sql, patterns,
                    {"an": a.nouns, "bn": b.nouns, "period": period.texts}, expect_rows=2)


def t_how_much_more(rng):
    a, b = _two_media(rng)
    period = _pick(rng, COMPARE_PERIODS)(rng)
    sql = (
        f"SELECT SUM(CASE WHEN medium = '{a.key}' THEN duration ELSE 0 END) "
        f"- SUM(CASE WHEN medium = '{b.key}' THEN duration ELSE 0 END) FROM immersion_event"
        + _where(period.clause)
    )
    patterns = (
        "How much more time did I spend on {an} than {bn} {period}?",
        "Difference in minutes between {an} and {bn} {period}",
        "how many more minutes of {an} than {bn} {period}",
    )
    return Instance(sql, patterns,
                    {"an": a.nouns, "bn": b.nouns, "period": period.texts}, positive=True)


def t_month_vs_month(rng):
    spec = _spec(rng)
    if rng.random() < 0.4:
        window = (
            "timestamp BETWEEN date('now', 'start of month', '-1 month') "
            "AND date('now', 'start of month', '+1 month', '-1 day')"
        )
        patterns = (
            "How much {noun} this month vs last month?",
            "{act} time this month compared to last month",
            "Did I spend more time {act} this month or last month?",
        )
        slots = {"noun": spec.nouns, "act": spec.acts}
    else:
        i, j = rng.sample(range(12), 2)
        (m1, names1), (m2, names2) = MONTHS[i], MONTHS[j]
        window = f"{THIS_YEAR} AND strftime('%m', timestamp) IN ('{m1}', '{m2}')"
        patterns = (
            "{noun} in {a} vs {b}",
            "Did I spend more time {act} in {a} or {b}?",
            "Compare my {noun} time in {a} and {b}",
        )
        slots = {"noun": spec.nouns, "act": spec.acts, "a": names1, "b": names2}
    sql = (
        "SELECT strftime('%Y-%m', timestamp) AS month, SUM(duration) FROM immersion_event"
        + _where(spec.sql, window)
        + " GROUP BY month"
    )
    return Instance(sql, patterns, slots, expect_rows=2)


def t_year_vs_year(rng):
    spec = _spec(rng)
    window = "strftime('%Y', timestamp) IN (strftime('%Y', 'now'), strftime('%Y', 'now', '-1 year'))"
    slots = {"noun": spec.nouns, "act": spec.acts}
    if rng.random() < 0.3:
        patterns = (
            "Did I spend more time {act} this year or last year?",
            "{noun} this year vs last year",
            "Compare {noun} for this year and last year",
        )
        month_clause = ""
    else:
        mm, names = rng.choice(MONTHS)
        month_clause = f"strftime('%m', timestamp) = '{mm}'"
        patterns = (
            "{noun} in {month} this year vs last year",
            "Did I spend more time {act} in {month} this year or last year?",
            "Compare my {month} {noun} time, this year and last year",
        )
        slots["month"] = names
    sql = (
        "SELECT strftime('%Y', timestamp) AS year, SUM(duration) FROM immersion_event"
        + _where(spec.sql, window, month_clause)
        + " GROUP BY year"
    )
    return Instance(sql, patterns, slots, expect_rows=2)


def t_avg_session(rng):
    spec, period = _spec(rng), _pick(rng, COUNT_PERIODS)(rng)
    sql = "SELECT AVG(duration) FROM immersion_event" + _where(spec.sql, period.clause)
    patterns = (
        "How long is an average {noun} session {period}?",
        "Average time per {noun} session {period}",
        "avg session length for {noun} {period}",
        "What's my average {noun} session {period}?",
    )
    return Instance(sql, patterns, {"noun": spec.nouns, "period": period.texts})


def t_longest_session(rng):
    spec, period = _spec(rng), _pick(rng, RANK_PERIODS)(rng)
    sql = (
        "SELECT title, duration FROM immersion_event"
        + _where(spec.sql, period.clause)
        + " ORDER BY duration DESC"
    )
    patterns = (
        "Longest {noun} session {period}?",
        "What was my longest {noun} session {period}?",
        "biggest single {noun} sitting {period}",
        "Which {noun} session was the longest {period}?",
    )
    return Instance(sql, patterns, {"noun": spec.nouns, "period": period.texts},
                    limit=1, ordered=True, tie_check=1)


def t_avg_per_day(rng):
    spec, period = _spec(rng), _pick(rng, COUNT_PERIODS)(rng)
    sql = "SELECT SUM(duration) * 1.0 / COUNT(DISTINCT timestamp) FROM immersion_event" + _where(
        spec.sql, period.clause
    )
    patterns = (
        "What is my average {noun} time per active day {period}?",
        "On days I do {noun}, how many minutes on average {period}?",
        "average minutes per active day of {noun} {period}",
    )
    return Instance(sql, patterns, {"noun": spec.nouns, "period": period.texts})


def t_no_data(rng):
    spec = _spec(rng)
    year = rng.choice(("2022", "2023", "2024"))
    sql = "SELECT COUNT(DISTINCT timestamp) FROM immersion_event" + _where(
        spec.sql, f"strftime('%Y', timestamp) = '{year}'"
    )
    patterns = (
        "How many days {act} in {year}?",
        "How many days did I spend {act} in {year}?",
        "Number of days with {noun} in {year}",
    )
    return Instance(sql, patterns, {"act": spec.acts, "noun": spec.nouns, "year": (year,)},
                    no_data=True)


UNANSWERABLE_PATTERNS = (
    "What was my favorite {sing} {period}?",
    "Which {sing} had the best rating {period}?",
    "How many pages did I read {period}?",
    "How many chapters of {title} have I read?",
    "Who made the {sing} I spent the most time on {period}?",
    "What time did I start {act} yesterday?",
    "What was the worst {sing} I {past} {period}?",
    "How many words did I read {period}?",
    "Did I enjoy {title}?",
    "How much money did I spend on {things} {period}?",
    "What is my reading speed in pages per hour?",
    "Which {sing} should I try next?",
    "What time did I finish {title}?",
)


def t_unanswerable(rng):
    spec = _spec(rng, MEDIA_ONLY)
    period = _pick(rng, (per_this_year, per_month, per_last_months, per_all))(rng)
    patterns = tuple(rng.sample(UNANSWERABLE_PATTERNS, 4))
    fragment = _pick(rng, TITLE_FRAGMENTS)
    slots = {"sing": spec.sing, "period": period.texts, "title": (fragment,),
             "act": spec.acts, "past": (spec.past,), "things": spec.things}
    return Instance(UNANSWERABLE, patterns, slots,
                    key=f"unanswerable|{patterns}|{spec.key}|{period.texts}|{fragment}")


TEMPLATES = (
    Template("total", "Totals", t_total),
    Template("total_title", "Title filters", t_total_title),
    Template("days_title", "Title filters", t_days_title),
    Template("sessions_title", "Title filters", t_sessions_title, unseen=True),
    Template("first_last", "Title filters", t_first_last),
    Template("top_titles", "Rankings", t_top_titles),
    Template("top_title", "Rankings", t_top_title),
    Template("top_media", "Rankings", t_top_media),
    Template("busiest_day", "Rankings", t_busiest_day),
    Template("distinct_titles", "Counts", t_distinct_titles),
    Template("days", "Counts", t_days),
    Template("sessions", "Counts", t_sessions),
    Template("missing_title", "Counts", t_missing_title, unseen=True),
    Template("list_titles", "Lists", t_list_titles),
    Template("best_time_of_day", "Time patterns", t_best_time_of_day),
    Template("weekday", "Time patterns", t_weekday),
    Template("time_of_day_total", "Time patterns", t_time_of_day_total, unseen=True),
    Template("compare_time", "Comparisons", t_compare_time),
    Template("compare_days", "Comparisons", t_compare_days),
    Template("how_much_more", "Comparisons", t_how_much_more),
    Template("month_vs_month", "Comparisons", t_month_vs_month),
    Template("year_vs_year", "Comparisons", t_year_vs_year, unseen=True),
    Template("avg_session", "Averages and extremes", t_avg_session),
    Template("longest_session", "Averages and extremes", t_longest_session),
    Template("avg_per_day", "Averages and extremes", t_avg_per_day, unseen=True),
    Template("no_data", "No-data and unanswerable", t_no_data),
    Template("unanswerable", "No-data and unanswerable", t_unanswerable),
)

# -------------------------------------------------------------------- wording

_SLOT = re.compile(r"(\{\w+\})")


def _typo(word: str, rng) -> str:
    i = rng.randint(1, len(word) - 3)
    if rng.random() < 0.5:
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]  # swap two letters
    return word[:i] + word[i + 1:]  # drop a letter


def render(pattern: str, slots: dict, rng, noise: bool) -> str:
    """Fill a wording pattern with random surface forms, optionally adding noise."""
    parts = _SLOT.split(pattern)
    out = []
    for index, part in enumerate(parts):
        slot = _SLOT.fullmatch(part)
        if slot:
            out.append(str(rng.choice(slots[slot.group(0)[1:-1]])))
            continue
        if noise:
            words = part.split(" ")
            for k, word in enumerate(words):
                if word.isascii() and word.isalpha() and word.islower() and len(word) >= 6:
                    if rng.random() < 0.2:
                        words[k] = _typo(word, rng)
            part = " ".join(words)
        out.append(part)
    text = "".join(out)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([?.,])", r"\1", text)
    if noise:
        if rng.random() < 0.3 and text[:1].isascii() and text[:1].isupper():
            text = text[0].lower() + text[1:]
        if rng.random() < 0.3:
            text = text.rstrip("?.")
    return text
