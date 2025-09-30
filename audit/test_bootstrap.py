"""Independent, synthetic checks of the release 2 moving-block bootstrap.

Run from the repository root with python -B -m pytest -q -p no:cacheprovider audit/test_bootstrap.py

Only the release module and protocol are loaded. These tests verify the
calculation for an ordered series of retained days, not its sampling coverage.
In particular, skipped calendar dates are invisible once dates are discarded.
"""
import importlib.util
from itertools import combinations, product
from math import ceil
from pathlib import Path
from statistics import fmean, quantiles
import sys
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest


@pytest.fixture(scope="module")
def release():
    # The production file prepends a directory to sys.path and imports flat
    # module names. Keep the test independent of other suites and all caches.
    path = Path(__file__).resolve().parents[1] / "execution" / "release2" / "release2.py"
    spec = importlib.util.spec_from_file_location("_audited_release2", path)
    module = importlib.util.module_from_spec(spec)
    stubs = {"data": SimpleNamespace(load=None, ORDER=0), "model": SimpleNamespace(), "study": SimpleNamespace()}
    with patch.object(sys, "path", sys.path.copy()), patch.dict(sys.modules, stubs):
        spec.loader.exec_module(module)
    return module


def reference_draws(days, block, starts):
    # Materialize the actual overlapping windows and concatenate chosen
    # windows left to right. Only the last one can be partially retained.
    windows = [days[i:i + block] for i in range(len(days) - block + 1)]
    return [fmean([x for i in row for x in windows[i]][:len(days)]) for row in starts]


def enumerate_draws(release, days, block):
    count = len(days) - block + 1
    starts = list(product(range(count), repeat=ceil(len(days) / block)))
    expected = reference_draws(days, block, starts)
    # Inject every possible sequence of starts once. The resampler still
    # constructs its own blocks and has to request exactly the right support.
    with patch.object(release.np.random, "default_rng") as rng:
        integers = rng.return_value.integers
        integers.return_value = np.array(starts)
