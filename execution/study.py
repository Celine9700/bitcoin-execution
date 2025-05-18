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
