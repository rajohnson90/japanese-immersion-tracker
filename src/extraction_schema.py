"""Field definitions for the homework 10 optimized extraction prompt,
reused as-is for homework 11 (Decision 8 in the homework 11 ADR), plus the
time_of_day bucket added for the immersion tracker (ADR 0001).
"""

MEDIUM_OPTIONS = ["novel", "manga", "anime", "drama", "film", "game", "other"]

# morning 5:00-11:59am, afternoon 12:00-4:59pm, night 5:00pm-4:59am.
# None (stored as NULL) means the entry did not say.
TIME_OF_DAY_OPTIONS = ["morning", "afternoon", "night"]


# Words the model uses for a bucket instead of the bucket name. "evening"
# is the common one: the 8B model prefers it to "night" for "tonight" and
# "before bed". ADR 0001 folded evening into night (night starts at 5pm).
TIME_OF_DAY_SYNONYMS = {
    "evening": "night",
    "tonight": "night",
    "late night": "night",
    "midnight": "night",
    "overnight": "night",
    "noon": "afternoon",
    "midday": "afternoon",
    "lunchtime": "afternoon",
    "dawn": "morning",
    "early morning": "morning",
}


def clean_time_of_day(value) -> str | None:
    """A valid bucket, lower-cased, or None for anything else (missing,
    null, empty, or a value that is not a bucket or a known synonym).
    """
    if not isinstance(value, str):
        return None
    value = value.strip().lower()
    value = TIME_OF_DAY_SYNONYMS.get(value, value)
    return value if value in TIME_OF_DAY_OPTIONS else None
