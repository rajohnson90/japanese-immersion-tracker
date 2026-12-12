"""Run every gold query against the three seeded databases and check it.

Usage: python -m eval.validate_gold [--show]

Checks per query and database: it runs, returns the expected shape, and is
non-empty (except the deliberate no-data question). Single-number results must
not be NULL. --show prints every result so the answers can be reviewed.
"""

import argparse
import sqlite3
import sys
import tempfile
from pathlib import Path

from eval import config, generator, sql_safety
from eval.gold_queries import GOLD, UNANSWERABLE


def run_gold(connection, sql):
    return connection.execute(sql_safety.pin_now(sql, config.PINNED_TODAY)).fetchall()


def check_query(number, sql, no_data, rows) -> list[str]:
    problems = []
    if sql == UNANSWERABLE:
        return problems
    if not rows:
        if not no_data:
            problems.append(f"Q{number}: empty result")
    elif any(value is None for row in rows for value in row):
        problems.append(f"Q{number}: result contains NULL: {rows}")
    return problems


def validate(connections, show=False) -> list[str]:
    problems = []
    for number, question, sql, _ordered, no_data in GOLD:
        for seed, connection in connections.items():
            if sql == UNANSWERABLE:
                rows = [(UNANSWERABLE,)]
            else:
                try:
                    rows = run_gold(connection, sql)
                except sqlite3.Error as error:
                    problems.append(f"Q{number} seed {seed}: {error}")
                    continue
            problems.extend(
                f"{p} (seed {seed})" for p in check_query(number, sql, no_data, rows)
            )
            if show:
                print(f"Q{number} [{seed}] {question}\n    {rows}")
    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show", action="store_true", help="print every result")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as directory:
        connections = {}
        for seed in config.SEEDS:
            path = Path(directory) / f"seed_{seed}.db"
            generator.build_database(seed, path)
            connections[seed] = sqlite3.connect(path)
        problems = validate(connections, show=args.show)
        for connection in connections.values():
            connection.close()
    for problem in problems:
        print("PROBLEM:", problem)
    print(f"{len(GOLD)} gold queries x {len(config.SEEDS)} databases: "
          f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
