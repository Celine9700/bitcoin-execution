"""The C++ engine against the independent Python version."""
import io
import itertools
import tarfile

import numpy as np
import pytest

from conftest import message
import data
import reference

PILOT = data.ROOT / "pilot" / "cache" / "BTC-USDT-L2orderbook-400lv-2025-08-31.tar.gz"


def compare(lines, strict, *extra):
    options = ["strict"] * strict + list(extra)
    signals, fills, quality = data.run_engine(io.BytesIO(b"".join(lines)), "BTC-USDT", options=options)
    rows = lambda table: list(zip(*(v.tolist() for v in table.values())))
    want_signals, want_fills = reference.sample(lines, data.ORDER, data.FEED_DELAYS, data.WAITS, strict)
    got = rows(signals)
    assert rows(fills) == want_fills
