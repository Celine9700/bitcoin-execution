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
