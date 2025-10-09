"""Release 2: six later weeks of BTC, then the same frozen policy on ETH.

  python release2.py prepare dev     stream and replay the training and validation days
  python release2.py develop         fit and select, write reports/development.json
  python release2.py freeze          lock code, protocol, data and models
  python release2.py prepare test    stream and replay the locked BTC and ETH days
  python release2.py test            open the locked days, once
  python release2.py secondary       delays, placebo and volatility, after the test

Release 1's code is imported and never edited. Raw files are replayed as they download
and are not stored. An interrupted run continues where it stopped.
"""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import hashlib
from http.client import HTTPException
import json
from pathlib import Path
import sys
import tarfile
import time
from urllib.request import urlopen

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import data
import model
import study

PROTOCOL = json.loads((HERE / "protocol.json").read_text(encoding="utf-8"))
REPORTS = HERE / "reports"
SAMPLES = HERE / "cache" / "samples"
MANIFEST = HERE / "manifest.json"
MARKETS = {"SPOT": "spot", "SWAP": "swap"}
PAIR = ("spot_ridge", "spot_swap_ridge")
read_day, btc_order = data.load, data.ORDER


def save(path, value):
    path.parent.mkdir(exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    part.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dates(split):
    first, last = (datetime.fromisoformat(d) for d in PROTOCOL["dates_inclusive"][split])
    return [(first + timedelta(i)).date().isoformat() for i in range((last - first).days + 1)]


def order_units(asset):
    return round(float(PROTOCOL["assets"][asset]["order_coins"]) * 1e8)


def use(asset):
    """Point release 1's code at one asset."""
    data.ORDER = order_units(asset)
    data.SAMPLES = SAMPLES / asset
    names = [HERE / "build" / f"engine_{asset}{end}" for end in (".exe", "")]
    data.engine = lambda: next(p for p in names if p.exists())
    ratio = data.ORDER / btc_order

    def load(day, market, strict=False):
        signals, fills = read_day(day, market, strict)
        if market == "SPOT":
            for table in signals.values():
                for side in ("bid_depth", "ask_depth"):
                    table[side] = table[side] / ratio
        return signals, fills
    data.load = load


class Hashed:
    """A download that is hashed and counted while something else reads it."""

    def __init__(self, stream):
        self.stream, self.sha, self.size, self.error = stream, hashlib.sha256(), 0, None

    def read(self, n=-1):
        try:
            block = self.stream.read(n)
        except Exception as e:
            self.error = e  # the engine wrapper swallows read errors, so remember this one
            raise
        self.sha.update(block)
