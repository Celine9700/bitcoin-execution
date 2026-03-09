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
