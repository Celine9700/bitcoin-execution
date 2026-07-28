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
