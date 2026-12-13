"""Field definitions for the homework 10 optimized extraction prompt,
reused as-is for homework 11 (Decision 8 in adr/homework_11.md), plus the
time_of_day bucket added for the immersion tracker (ADR 0001).
"""

MEDIUM_OPTIONS = ["novel", "manga", "anime", "drama", "film", "game", "other"]

# morning 5:00-11:59am, afternoon 12:00-4:59pm, night 5:00pm-4:59am.
# None (stored as NULL) means the entry did not say.
TIME_OF_DAY_OPTIONS = ["morning", "afternoon", "night"]


def clean_time_of_day(value) -> str | None:
    """A valid bucket, lower-cased, or None for anything else (missing,
    null, empty, or a value the model invented such as "evening").
    """
    if not isinstance(value, str):
        return None
    value = value.strip().lower()
    return value if value in TIME_OF_DAY_OPTIONS else None
