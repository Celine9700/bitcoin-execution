from datetime import UTC, datetime
import io
import json
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import data


def message(instrument, ts, action, bids, asks):
    text = lambda side: [[f"{px / 10:.1f}", f"{qty:.8f}", "1"] for px, qty in side]
    return json.dumps({"instId": instrument, "action": action, "ts": str(ts), "asks": text(asks), "bids": text(bids)},
                      separators=(",", ":")).encode() + b"\n"


def market(day, lag_steps, seed, minutes=25, step=100):
    """Two books on one shared price path. Spot copies futures `lag_steps` steps later.
