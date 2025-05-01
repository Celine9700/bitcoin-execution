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
