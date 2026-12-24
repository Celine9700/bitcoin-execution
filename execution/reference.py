"""Slow second implementation of the engine's sampler, used only to check it.

Shares no code with the C++ version: json for parsing, Decimal for units, plain
dictionaries for the book, and a full sort whenever a level is needed.
"""
from bisect import bisect_left, bisect_right
from decimal import Decimal
import json
import math

STRIDE = 5000


def whole(text, unit):
    n = Decimal(text) * unit
    if n != int(n):
        raise ValueError(text)
    return int(n)


def take(levels, want):
    filled = notional = 0
    for px, qty in levels:
        used = min(qty, want - filled)
        filled += used
        notional += used * px
    return filled, notional


def sample(lines, order, delays, waits, strict=False):
    """Return (signal rows, execution rows) with the engine's columns as tuples."""
    messages = [json.loads(x) for x in lines]
    times = [int(m["ts"]) for m in messages]
    # Index of the last message visible at a cutoff, or -1.
    visible = (lambda c: bisect_left(times, c) - 1) if strict else (lambda c: bisect_right(times, c) - 1)
    points = sorted([(-d, "S", d) for d in delays] + [(w, "X", w) for w in waits if order])
    grid = math.ceil((times[0] - points[0][0]) / STRIDE) * STRIDE
    cuts = []
    while True:
        for offset, kind, value in points:
            cut = grid + offset
            if not (cut <= times[-1] if strict else cut < times[-1]):
                break
            cuts.append((visible(cut), grid, cut, kind, value))
        else:
            grid += STRIDE
            continue
        break

    bids, asks, mids, signals, fills = {}, {}, [], [], []
    todo = iter(cuts)
    job = next(todo, None)
    for i, m in enumerate(messages):
        if m["action"] == "snapshot":
            bids, asks = {}, {}
        for book, rows in ((bids, m["bids"]), (asks, m["asks"])):
            for px, qty, _ in rows:
                key, size = whole(px, 10), whole(qty, 10**8)
                if size:
                    book[key] = size
                else:
                    book.pop(key, None)
        ok = bool(bids and asks) and max(bids) < min(asks)
        mids.append(max(bids) + min(asks) if ok else (mids[-1] if mids else 0))
        while job and job[0] == i:
            _, t, cut, kind, value = job
            b, a = sorted(bids.items(), reverse=True), sorted(asks.items())
            if kind == "X":
                row = [t, value, times[i], int(ok)]
                for want in (order, order // 2):
                    row += [*take(a, want), *take(b, want)] if ok else [0] * 4
                fills.append(tuple(row))
            else:
                past = [mids[j] if (j := visible(cut - 1000 * k)) >= 0 else 0 for k in range(61)]
                warm = past[-1] > 0
                row = [t, value, times[i], int(ok), int(warm)]
                row += [b[0][0], a[0][0], b[0][1], a[0][1], sum(q for _, q in b[:5]), sum(q for _, q in a[:5]),
                        mids[i]] if ok else [0] * 7
                if ok and warm:
                    moves = [1e4 * (x - y) / y for x, y in zip(past, past[1:])]
                    row += [mids[visible(cut - 100)], past[1], math.sqrt(math.fsum(r * r for r in moves) / 60)]
                else:
                    row += [0, 0, 0.0]
                signals.append(tuple(row))
            job = next(todo, None)
    return signals, fills
