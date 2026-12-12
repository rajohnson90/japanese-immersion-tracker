"""Build the seeded evaluation databases.

    uv run python -m eval.build_databases [--out DIR]

Writes one SQLite file per seed in `eval.config.SEEDS` (default
eval/databases/, which is gitignored). The output is deterministic, so
re-running produces identical data.
"""

import argparse
import sqlite3
from pathlib import Path

from eval import config, generator


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out",
        type=Path,
        default=config.DATABASE_DIR,
        help="directory for the database files (default: eval/databases)",
    )
    args = parser.parse_args(argv)

    print(f"Pinned today: {config.PINNED_TODAY.isoformat()}")
    for seed in config.SEEDS:
        path = args.out / f"seed_{seed}.db"
        attempt = generator.build_database(seed, path)
        connection = sqlite3.connect(path)
        events, first, last = connection.execute(
            "SELECT COUNT(*), MIN(timestamp), MAX(timestamp) FROM immersion_event"
        ).fetchone()
        connection.close()
        print(
            f"seed {seed}: attempt {attempt}, {events} events, "
            f"{first} to {last} -> {path}"
        )


if __name__ == "__main__":
    main()
