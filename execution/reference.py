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
