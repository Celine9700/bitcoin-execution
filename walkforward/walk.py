"""Rolling comparison of ridge regression, boosted trees and a small neural network.

  python walk.py run        fit and score every fold, write reports/folds/<n>.json
  python walk.py report     combine the folds and measure decision time, write reports/results.json
"""
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
import platform
import sys
import time

THREADS = 4
os.environ.setdefault("OMP_NUM_THREADS", str(THREADS))

import numpy as np
import polars as pl
from sklearn.ensemble import HistGradientBoostingRegressor

import pipeline

PROTOCOL, HERE = pipeline.PROTOCOL, pipeline.HERE
REPORTS = HERE / "reports"
MODELS, SPLIT = PROTOCOL["models"], PROTOCOL["folds"]
SIMPLE = ["immediate", "delayed", "equal_split"]
FEE = 1.0


def folds(days):
    """Train, validation and test days for each fold. Test weeks never overlap and end on the last day."""
    a, b, c, step, count = (SPLIT[k] for k in ("train_days", "validation_days", "test_days", "step_days", "count"))
    first = len(days) - c - (count - 1) * step
    if first < a + b:
        raise ValueError("Not enough days")
    starts = [first + i * step for i in range(count)]
    return [{"train": days[s - b - a:s - b], "validation": days[s - b:s], "test": days[s:s + c]} for s in starts]


class Day:
    """One day's decisions at one feed delay. Arrays have buys in row 0 and sells in row 1."""

    def __init__(self, day, delay=pipeline.DELAY, cache=pipeline.CACHE):
        frame = pl.scan_parquet(cache / "inputs" / f"{day}.parquet").filter(pl.col("delay") == delay).collect()
        self.day, self.names, n = day, pipeline.features(frame), len(frame) // 2
        if (frame["side"][:n] != 1).any() or not np.array_equal(frame["t"][:n], frame["t"][n:]):
            raise ValueError("Sides are out of order")
