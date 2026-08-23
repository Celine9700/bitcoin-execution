"""Small invented streams only, including exact ties and a final unfilled observation."""
import hashlib
import io
import json
import tarfile

import numpy as np
import pytest

from execution import data, reference
from research import phase_replay as phase


@pytest.fixture(scope="module")
def driver(tmp_path_factory):
    return phase.build(tmp_path_factory.mktemp("phase"))


def stream(market, shift=0):
    # Include repeated timestamps on the signal and fill clocks.
    times = [1000] + sorted(list(range(64000, 67001, 50)) + [64950, 65550]) + [69991]
    for i, t in enumerate(times):
        row = dict(instId=data.INSTRUMENTS[market], action="snapshot", ts=str(t - shift),
                   asks=[[str(102 + i), "1", "1"]], bids=[[str(100 + i), "2", "1"]])
        yield json.dumps(row, separators=(",", ":")).encode() + b"\n"


def expected(market, shift):
    """Independently shift every event, replay, then restore absolute timestamps."""
    rows = reference.sample(stream(market, shift), data.ORDER if market == "SPOT" else 0, [50], [50, 1050])
    tables = []
    for fields, records in zip((data.SIGNAL, data.EXECUTION), rows):
        table = {k: np.array([r[i] for r in records], dtype=float if k == "vol_bp" else np.int64)
                 for i, k in enumerate(fields)}
        table["t"] += shift
        table["source_ts"] += shift
