"""Release 2: six later weeks of BTC, then the same frozen policy on ETH.

  python release2.py prepare dev     stream and replay the training and validation days
  python release2.py develop         fit and select, write reports/development.json
  python release2.py freeze          lock code, protocol, data and models
  python release2.py prepare test    stream and replay the locked BTC and ETH days
  python release2.py test            open the locked days, once
  python release2.py secondary       delays, placebo and volatility, after the test

Release 1's code is imported and never edited. Raw files are replayed as they download
and are not stored. An interrupted run continues where it stopped.
"""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import hashlib
from http.client import HTTPException
import json
from pathlib import Path
import sys
import tarfile
import time
from urllib.request import urlopen

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import data
import model
import study

PROTOCOL = json.loads((HERE / "protocol.json").read_text(encoding="utf-8"))
REPORTS = HERE / "reports"
SAMPLES = HERE / "cache" / "samples"
