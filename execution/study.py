"""Run the frozen execution study in stages.

  python study.py prepare dev       download and replay October 5-9 (about 2.3 GB)
  python study.py develop           fit, select, write reports/development.json
  python study.py freeze            lock code, protocol, data digests and models
  python study.py prepare holdout   download and replay October 10-11 (about 0.4 GB)
  python study.py holdout           open the locked days, once
  python study.py secondary         delay grid, strict clock, fees and placebo
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import hashlib
import json
import sys

import data
import model

REPORTS = data.HERE / "reports"
FROZEN = REPORTS / "frozen.json"
POLICIES = ["spot_ridge", "spot_swap_ridge"]


def dates(split):
    first, last = (datetime.fromisoformat(d) for d in data.PROTOCOL["dates_inclusive"][split])
    return [(first + timedelta(i)).date().isoformat() for i in range((last - first).days + 1)]


TRAIN, VALIDATION, HOLDOUT = dates("train"), dates("validation"), dates("holdout")


def save(name, value):
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(paths):
    # Line endings differ between checkouts, so they are removed before hashing.
    return {p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in paths}


def fingerprint():
    code = [data.HERE / n for n in ("model.py", "data.py", "study.py", "cpp/book.hpp", "cpp/engine.cpp", "CMakeLists.txt")]
    return digest(code + [data.ROOT / "week1-protocol.json", data.ROOT / "week1-sources.json"])


def prepare(which):
    days = {"dev": TRAIN + VALIDATION, "holdout": HOLDOUT}[which]
    if which == "holdout":
        check_frozen()
    jobs = [(d, m) for d in days for m in data.INSTRUMENTS]

    def one(job):
        entry = data.prepare(*job)
        data.prepare(*job, strict=True)
        print(*job, f"{entry['messages']:,} messages, longest gap {entry['max_gap']} ms,",
              f"{entry['invalid_books']} invalid books", flush=True)
        return entry
    with ThreadPoolExecutor(3) as pool:  # mostly waiting on the network and the engine
