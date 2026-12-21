"""Field definitions for the homework 10 optimized extraction prompt,
reused as-is for homework 11 (Decision 8 in the homework 11 ADR), plus the
time_of_day bucket added for the immersion tracker (ADR 0001).
"""

import re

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


# The model tends to invent a time of day when the entry gives none (58.5% of
# such records on the test split). A time of day is kept only if the entry
# itself has a cue for one: a time-of-day word or a clock time. The check
# only allows a value through; it never creates one, so a cue in a title
# (e.g. "Midnight Diner") can let a made-up value pass, but it cannot add a
# time the model did not give.
_TIME_WORDS = (
    "morning|mornings|noon|midday|afternoon|evening|night|tonight|midnight|"
    "overnight|dawn|dusk|sunrise|sunset|breakfast|brunch|lunch|lunchtime|"
    "dinner|supper|bed|bedtime|sleep|sleeping|before work|after work|"
    "after school|before school|o'clock"
)
_TIME_CUE = re.compile(
    rf"\b(?:{_TIME_WORDS})\b"
    r"|\b\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)(?![a-z])"  # 7am, 9:30 pm
    r"|\b(?:[01]?\d|2[0-3]):[0-5]\d\b"  # 21:30
    r"|[朝昼夜夕晩]|午前|午後|深夜|寝る前",
    re.IGNORECASE,
)


def has_time_of_day_cue(entry_text: str) -> bool:
    """True if the entry says, in words or as a clock time, when in the day
    something happened.
    """
    return bool(_TIME_CUE.search(entry_text or ""))


def app_time_of_day(raw_time_of_day, entry_text: str | None) -> str | None:
    """The time_of_day value as the app presents it: a cleaned bucket, or
    None if the entry has no time-of-day cue - a model-invented time isn't
    shown even when it cleans up to a valid bucket (ADR 0001). `entry_text`
    of None means "the cue is already known to be present", for callers
    that have checked that independently of any particular entry's text.
    """
    cleaned = clean_time_of_day(raw_time_of_day)
    stated = entry_text is None or has_time_of_day_cue(entry_text)
    return cleaned if stated else None
