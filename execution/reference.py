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
