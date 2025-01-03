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
