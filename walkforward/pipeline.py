"""Turn the execution study's samples into Parquet tables, check them with DuckDB and build model inputs with Polars.

  python pipeline.py        write cache/raw and cache/inputs for every day in the protocol, then run the checks

cache/raw/signal/<day>-<market>.parquet   what could be seen, one row per decision time and feed delay
cache/raw/fill/<day>-<market>.parquet     what an order would have paid, one row per decision time and wait
cache/inputs/<day>.parquet                one row per decision, side and feed delay, with inputs and outcomes
"""
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys

import duckdb
import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
EXECUTION = HERE.parent / "execution"
PROTOCOL = json.loads((HERE / "protocol.json").read_text(encoding="utf-8"))
