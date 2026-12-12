-- Schema for the immersion log (SQLite).
--
-- Decisions reflected here (see docs/adr/0002-text-to-sql-evaluation.md):
--   * timestamp holds the DATE only (YYYY-MM-DD).
--   * time_of_day is a separate nullable bucket:
--       'morning'   = 5:00am - 11:59am
--       'afternoon' = 12:00pm - 4:59pm
--       'night'     = 5:00pm - 4:59am
--   * medium uses a fixed list validated in application code:
--       novel, manga, anime, drama, film, game, other
--   * One row per episode or session.
--
-- The journal_entry table is defined elsewhere (not yet decided).

CREATE TABLE IF NOT EXISTS immersion_event (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    journal_entry_id INTEGER NOT NULL REFERENCES journal_entry(id),
    title TEXT,
    timestamp TEXT NOT NULL,
    time_of_day TEXT,
    duration INTEGER NOT NULL,
    medium TEXT NOT NULL
);
