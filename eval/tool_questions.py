"""Questions for scoring Ask Llama's Fixed tools mode.

Each entry is (number, tool, question, arguments): the tool a correct reply
would pick and the arguments it would give, with today as 2026-12-16 (a
Wednesday), the same pinned date as the SQL evaluation. The data in the
seeded databases runs from 2025-01-01 to 2026-12-15, so "until today" and
"until the end of the year" give the same result.

Scoring (eval/run_tools.py) runs the model's tool call and the gold call on
all three seeded databases and compares what they return, so two different
date ranges that cover the same data both count as right. Titles used here
are ones every seeded database contains.

"All time" uses start 0001-01-01 and end = today, as the tool prompt says.
Questions the six tools cannot answer at all are not in this set; the tool
mode has no way to say "I cannot answer", which is a known limit.
"""

ALL_TIME = {"start": "0001-01-01", "end": "2026-12-16"}


def span(start: str, end: str) -> dict:
    return {"start": start, "end": end}


Q = []


def add(tool: str, question: str, **arguments) -> None:
    Q.append((len(Q) + 1, tool, question, arguments))


# --- hours_by_title ---------------------------------------------------------
add("hours_by_title", "How many hours have I spent on Tales of Vesperia?",
    **ALL_TIME, title="Tales of Vesperia")
add("hours_by_title", "hours of Midnight Diner this year",
    **span("2026-01-01", "2026-12-31"), title="Midnight Diner")
add("hours_by_title", "How long did I spend on 半沢直樹 from January to June?",
    **span("2026-01-01", "2026-06-30"), title="半沢直樹")
add("hours_by_title", "total hours on Xenoblade Chronicles 3 last year",
    **span("2025-01-01", "2025-12-31"), title="Xenoblade Chronicles 3")
add("hours_by_title", "How much time have I put into 葬送のフリーレン from June to August?",
    **span("2026-06-01", "2026-08-31"), title="葬送のフリーレン")
add("hours_by_title", "hours spent on コンビニ人間 in 2025",
    **span("2025-01-01", "2025-12-31"), title="コンビニ人間")

# --- hours_by_medium --------------------------------------------------------
add("hours_by_medium", "How many hours of anime did I watch this year?",
    **span("2026-01-01", "2026-12-31"), medium="anime")
add("hours_by_medium", "Hours reading novels in 2025",
    **span("2025-01-01", "2025-12-31"), medium="novel")
add("hours_by_medium", "How long have I played games in total?",
    **ALL_TIME, medium="game")
add("hours_by_medium", "how many hours of manga last month",
    **span("2026-11-01", "2026-11-30"), medium="manga")
add("hours_by_medium", "Time spent on dramas between January and April",
    **span("2026-01-01", "2026-04-30"), medium="drama")
add("hours_by_medium", "total hours of film this year",
    **span("2026-01-01", "2026-12-31"), medium="film")

# --- top_titles -------------------------------------------------------------
add("top_titles", "What are my top 3 titles this year?",
    **span("2026-01-01", "2026-12-31"), n=3)
add("top_titles", "my 5 most-consumed titles of all time",
    **ALL_TIME, n=5)
add("top_titles", "Which title did I spend the most time on in 2025?",
    **span("2025-01-01", "2025-12-31"), n=1)
add("top_titles", "top 5 titles from July to September",
    **span("2026-07-01", "2026-09-30"), n=5)
add("top_titles", "Rank my top 10 titles last year",
    **span("2025-01-01", "2025-12-31"), n=10)
add("top_titles", "what were my top 3 things in the first half of this year",
    **span("2026-01-01", "2026-06-30"), n=3)

# --- top_mediums ------------------------------------------------------------
add("top_mediums", "What are my top 3 media this year by hours?",
    **span("2026-01-01", "2026-12-31"), n=3)
add("top_mediums", "Which medium do I spend the most time on?",
    **ALL_TIME, n=1)
add("top_mediums", "top 2 types of media in 2025",
    **span("2025-01-01", "2025-12-31"), n=2)
add("top_mediums", "my 4 most-used mediums between September and November",
    **span("2026-09-01", "2026-11-30"), n=4)
add("top_mediums", "Rank all my media types by hours this year",
    **span("2026-01-01", "2026-12-31"), n=7)
add("top_mediums", "top 3 mediums for the first half of 2026",
    **span("2026-01-01", "2026-06-30"), n=3)

# --- busiest_month ----------------------------------------------------------
add("busiest_month", "Which month did I immerse the most this year?",
    **span("2026-01-01", "2026-12-31"))
add("busiest_month", "What is my busiest month ever?", **ALL_TIME)
add("busiest_month", "What was my busiest month last year?",
    **span("2025-01-01", "2025-12-31"))
add("busiest_month", "Which month from March to August had the most hours?",
    **span("2026-03-01", "2026-08-31"))
add("busiest_month", "most active month in the first half of 2025",
    **span("2025-01-01", "2025-06-30"))
add("busiest_month", "Which month was my biggest in the second half of this year?",
    **span("2026-07-01", "2026-12-31"))

# --- busiest_year -----------------------------------------------------------
add("busiest_year", "What's my busiest year?", **ALL_TIME)
add("busiest_year", "Which year did I immerse the most?", **ALL_TIME)
add("busiest_year", "Which year has the most hours logged?", **ALL_TIME)
add("busiest_year", "Was 2025 or 2026 my bigger year for immersion?",
    **span("2025-01-01", "2026-12-31"))
add("busiest_year", "In which year did I log the most time since the start of 2025?",
    **span("2025-01-01", "2026-12-16"))
add("busiest_year", "my best year of immersion", **ALL_TIME)

QUESTIONS = tuple(Q)
