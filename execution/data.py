"""Turn raw OKX depth archives into small daily sample files, through the C++ engine."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
from urllib.request import urlopen

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RAW = HERE / "cache" / "raw"
SAMPLES = HERE / "cache" / "samples"
MANIFEST = HERE / "manifest.json"
PROTOCOL = json.loads((ROOT / "week1-protocol.json").read_text(encoding="utf-8"))
CATALOG = json.loads((ROOT / "week1-sources.json").read_text(encoding="utf-8"))
INSTRUMENTS = {"SPOT": "BTC-USDT", "SWAP": "BTC-USDT-SWAP"}
FEED_DELAYS = [0, 50, 100, 250, 500]
T = PROTOCOL["timing_ms"]
WAITS = [T["calculation_and_transit"] + w for w in T["action_wait"]]
ORDER = round(PROTOCOL["orders"]["size_btc"] * 1e8)

SIGNAL = "t delay source_ts valid warm bid ask bid_qty ask_qty bid_depth ask_depth mid2 mid2_100ms mid2_1s vol_bp".split()
EXECUTION = ("t wait source_ts valid buy_filled buy_notional sell_filled sell_notional "
             "half_buy_filled half_buy_notional half_sell_filled half_sell_notional").split()
QUALITY = "messages snapshots first_ts last_ts max_gap invalid_books".split()


def engine():
    for name in ("engine.exe", "engine"):
        if (HERE / "build" / name).exists():
            return HERE / "build" / name
    raise FileNotFoundError("Build the engine first: cmake -S . -B build && cmake --build build")


def parse(text):
    """Split engine output into typed columns."""
    rows = {"S": [], "X": [], "Q": []}
    for line in text.splitlines():
        kind, *fields = line.split(",")
        rows[kind].append(fields)
    if len(rows["Q"]) != 1:
        raise ValueError("Engine output is incomplete")

    def columns(names, data):
        out = {}
        for i, name in enumerate(names):
            out[name] = np.array([r[i] for r in data], dtype=float if name == "vol_bp" else np.int64)
        return out
    return columns(SIGNAL, rows["S"]), columns(EXECUTION, rows["X"]), dict(zip(QUALITY, map(int, rows["Q"][0])))
