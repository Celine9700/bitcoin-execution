"""Reproduce one descriptive BTC spot experiment, offline after the first run."""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import tarfile
from bisect import bisect_left, insort
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
URL = ("https://static.okx.com/cdn/okx/match/orderbook/L2/400lv/daily/"
       "20250831/BTC-USDT-L2orderbook-400lv-2025-08-31.tar.gz")
SHA256 = "9092fcede3f460eebc1070ae9f695e45214e00962d6c296529b6b458e227a369"
DELAYS = (0, 50, 100, 250, 500, 1000)
HOLD_MS = 1000
STRIDE_MS = 2000
MAX_AGE_MS = 1000
OFFSETS = sorted(set(DELAYS) | {d + HOLD_MS for d in DELAYS})


def archive() -> Path:
    path = HERE / "cache" / URL.split("/")[-1]
    path.parent.mkdir(exist_ok=True)
    src = path if path.exists() else path.with_suffix(".part")
    if src != path:
        with urlopen(URL, timeout=120) as response, src.open("wb") as dst:
            shutil.copyfileobj(response, dst, 1 << 20)
    with src.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA256:
            raise ValueError(f"Unexpected archive content in {src}. Check source revision.")
    if src != path:
        src.replace(path)
    return path


class Side:
    """Sorted integer price levels and absolute displayed quantities."""
    def __init__(self):
        self.levels = []
        self.qty = {}

    def update(self, levels):
        prices, qty = self.levels, self.qty
        for row in levels:
            px, size = float(row[0]) * 10, float(row[1])
            key = round(px)
            if abs(px - key) > 1e-6 or key <= 0 or size < 0 or not math.isfinite(size):
                raise ValueError(f"Unexpected tick or size {row}")
            if size == 0:
                if key in qty:
                    del qty[key]
                    prices.pop(bisect_left(prices, key))
            else:
                if key not in qty:
                    insort(prices, key)
                qty[key] = size


class Quote(NamedTuple):
    ts: int
    bid: int
    ask: int
    bid_size: float
    ask_size: float

    @property
    def mid(self):
        return (self.bid + self.ask) / 2


def quotes(lines, stats):
    last = None
    for line in lines:
        obj = json.loads(line)
        ts = int(obj["ts"])
        if obj["instId"] != "BTC-USDT" or (last is not None and ts < last):
            raise ValueError("Unexpected symbol or time reversal")
        if obj["action"] == "snapshot":
            bids, asks = Side(), Side()
            stats["snapshots"] += 1
        elif obj["action"] != "update" or last is None:
            raise ValueError("Expected a snapshot followed by updates")
        if last is None:
            stats["first_ms"] = ts
        else:
            stats["max_intermessage_ms"] = max(ts - last, stats["max_intermessage_ms"])
        last = stats["last_ms"] = ts
        stats["messages"] += 1
        bids.update(obj["bids"])
        asks.update(obj["asks"])
        if not bids.levels or not asks.levels or bids.levels[-1] >= asks.levels[0]:
            raise ValueError(f"Empty, locked or crossed book at {ts}")
        bid, ask = bids.levels[-1], asks.levels[0]
        yield Quote(ts, bid, ask, bids.qty[bid], asks.qty[ask])


def windows(stream):
    """Emit complete common windows only. A quote at a cutoff is observable."""
    prev = next(stream, None)
    if prev is None:
        return
    start = ((prev.ts + STRIDE_MS - 1) // STRIDE_MS) * STRIDE_MS
    row = {}
    idx = 0
    for current in stream:
        # Wait for a later timestamp in case another update shares the cutoff.
        while start + OFFSETS[idx] < current.ts:
            row[OFFSETS[idx]] = prev
            idx += 1
            if idx == len(OFFSETS):
                yield start, row
                start += STRIDE_MS
                row, idx = {}, 0
        prev = current
    # Omit the last incomplete window. Never extend beyond recorded data.


def score(side, entry, exit_):
    """Return signed mid change and two-sided crossing proxy in basis points."""
    scale = 10_000 / entry.mid
    mid = side * (exit_.mid - entry.mid) * scale
    gross = (exit_.bid - entry.ask if side > 0 else entry.bid - exit_.ask) * scale
    return mid, gross


def experiment(lines):
    stats = dict(messages=0, snapshots=0, max_intermessage_ms=0, windows=0,
                 stale=0, ties=0, positive_signal=0, negative_signal=0)
    totals = {d: [0.0, 0.0, 0, 0] for d in DELAYS}
    for t, row in windows(quotes(lines, stats)):
        stats["windows"] += 1
        # Drop the whole window so all six delays use the same sample.
        if any(t + offset - q.ts > MAX_AGE_MS for offset, q in row.items()):
            stats["stale"] += 1
            continue
        q = row[0]
        if q.bid_size == q.ask_size:
            stats["ties"] += 1
            continue
        side = 1 if q.bid_size > q.ask_size else -1
        stats["positive_signal" if side > 0 else "negative_signal"] += 1
        for d in DELAYS:
            mid, gross = score(side, row[d], row[d + HOLD_MS])
            a = totals[d]
            a[0] += mid
            a[1] += gross
            a[2] += mid > 0
            a[3] += mid == 0
    n = stats["positive_signal"] + stats["negative_signal"]
    if not n:
        raise ValueError("No eligible observations")
    for k in ["first", "last"]:
        stats[k + "_utc"] = datetime.fromtimestamp(stats.pop(k + "_ms")/1000, UTC).isoformat()
    rows = []
    for d, (mid, gross, right, flat) in totals.items():
        rows.append(dict(delay_ms=d, observations=n, correct=right, unchanged=flat,
                         wrong=n-right-flat, signed_mid_bp=round(mid/n, 8),
                         crossed_bp=round(gross/n, 8), net_at_1bp_per_side=round(gross/n-2, 8)))
    return dict(url=URL, sha256=SHA256, horizon_ms=HOLD_MS, stride_ms=STRIDE_MS,
                max_quote_age_ms=MAX_AGE_MS, quality=stats, results=rows)


if __name__ == "__main__":
    with tarfile.open(archive(), "r:gz") as tar:
        data = tar.next()
        if not data or not data.isfile() or not data.name.endswith(".data"):
            raise ValueError("Unexpected archive structure")
        with tar.extractfile(data) as lines:
            result = experiment(lines)
        if tar.next() is not None:
            raise ValueError("Expected a single data member")
    report = json.dumps(result, indent=2)
    (HERE / "results.json").write_text(report + "\n", encoding="utf-8")
    print(report)
