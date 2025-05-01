"""Load the sample files into SQLite and run every rule in audit.sql.

Usage: python audit.py 2026-10-05 2026-10-06 ...
"""
from pathlib import Path
import sqlite3
import sys

import data


def rules():
    for block in (Path(__file__).with_name("audit.sql")).read_text(encoding="utf-8").split("-- name: ")[1:]:
        name, query = block.split("\n", 1)
        yield name.strip(), query


def database(days, strict=False):
    db = sqlite3.connect(":memory:")
    db.execute(f"CREATE TABLE signal (day, market, {', '.join(data.SIGNAL)})")
    db.execute(f"CREATE TABLE fill (day, market, {', '.join(data.EXECUTION)})")
    for day in days:
        for market in data.INSTRUMENTS:
            for table, names, groups in zip(("signal", "fill"), (data.SIGNAL, data.EXECUTION), data.load(day, market, strict)):
                for columns in groups.values():
                    rows = zip(*(columns[n].tolist() for n in names))
                    db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * (len(names) + 2))})",
                                   ((day, market, *r) for r in rows))
    db.execute("CREATE INDEX fill_key ON fill (day, market, t)")
    return db


def violations(db):
    return {name: db.execute(query).fetchall() for name, query in rules()}


if __name__ == "__main__":
    if not sys.argv[1:]:
        raise SystemExit(__doc__)
    connection = database(sys.argv[1:])
    found = violations(connection)
    for name, rows in found.items():
        print(f"{'FAIL' if rows else 'ok  '} {name}" + (f": {len(rows)} rows, first {rows[0]}" if rows else ""))
    print("\nday, market, decisions, older than 1 s at a 50 ms delay, invalid books")
    for row in connection.execute("""SELECT day, market, COUNT(*), SUM(t - delay - source_ts > 1000), SUM(valid = 0)
                                     FROM signal WHERE delay = 50 GROUP BY 1, 2"""):
        print(*row, sep=", ")
    raise SystemExit(any(found.values()))
