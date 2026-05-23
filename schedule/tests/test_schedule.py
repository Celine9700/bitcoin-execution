import importlib.util
import io
import json
from pathlib import Path
import random
import sys

import polars as pl
import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import reference
import study

_spec = importlib.util.spec_from_file_location("execution_fixtures", HERE.parents[1] / "execution" / "tests" / "conftest.py")
_fixtures = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_fixtures)


def message(ts, action, bids, asks):
    coins = lambda side: [(price, units / 10**8) for price, units in side]
    return _fixtures.message("BTC-USDT", ts, action, coins(bids), coins(asks))


START = 300_000  # 00:05 on day zero


def flat(until=700_000, size=10**7, step=500):
    """A market that never moves: 99.9 bid, 100.1 ask, a new snapshot every half second."""
    return [message(t, "snapshot", [(999_000 - 10 * k, size) for k in range(5)], [(999_010 + 10 * k, size) for k in range(5)]) for t in range(0, until, step)]


def run(lines, scenarios, signals=()):
    return study.replay(io.BytesIO(b"".join(lines)), signals, scenarios)


def one(frame, **match):
    row = frame.filter(*(pl.col(k) == v for k, v in match.items()))
    assert len(row) == 1
    return row.row(0, named=True)


def messy(seed):
    """Prices that jump, thin levels, single updates, a silence and a broken book."""
    rng = random.Random(seed)
    mid, lines, t = 1_000_000, [], 0
    while t < 1_000_000:
        mid += rng.randint(-25, 25)
        levels = lambda sign: [(mid + sign * (1 + 7 * k), rng.randint(1, 4) * 10**6) for k in range(12)]
        if rng.random() < .3 or not lines:
            lines.append(message(t, "snapshot", levels(-1), levels(1)))
            last = mid
        else:  # change a few prices near the last snapshot, sometimes to zero, sometimes across the other side
