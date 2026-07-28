"""Run from the repository root with python -m research.order_study [--phase]."""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import platform
import sys

import numpy as np
import scipy
from threadpoolctl import threadpool_limits

from .tail_policy import Panel, evaluate, solve

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DESIGN = HERE / "order_design.json"
DEV = tuple(f"2026-10-{n:02d}" for n in range(5, 10))
FRACTION = np.array([0.0, 0.5, 1.0])


@contextmanager
def original_study():
    """Isolate the original flat imports from those of the liquidity study."""
    names = ("data", "model", "study")
    saved = {k: sys.modules.pop(k) for k in names if k in sys.modules}
    sys.path.insert(0, str(ROOT / "execution"))
    try:
        import study
        yield study
    finally:
        sys.path.pop(0)
        for k in names:
            sys.modules.pop(k, None)
        sys.modules.update(saved)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_dates(cfg):
    if tuple(cfg["fit"] + cfg["calibrate"] + cfg["inspect"]) != DEV or any(
            not cfg[k] for k in ("fit", "calibrate", "inspect")):
        raise ValueError("Only the five ordered development days are allowed")


def check_grid(signals, fills, day_end, stride):
    """Reject silent sample truncation before Day intersects the replay tables."""
    for table in signals:
        if np.any(np.diff(table["t"]) != stride):
            raise ValueError("Nonconsecutive decision grid")
    warm = [s["t"][s["warm"] == 1] for s in signals]
    expected = np.intersect1d(*warm)
    expected = expected[expected + max(fills) < day_end]
    for wait, x in fills.items():
        if not np.isin(expected, x["t"]).all():
            raise ValueError(f"Missing arrival record at wait {wait} ms")
    return expected


def load(study, date, scenario, inputs, phase=None):
    if date not in DEV or (phase is not None and date != DEV[-1]):
