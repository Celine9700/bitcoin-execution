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
