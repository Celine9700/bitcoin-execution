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

    lag_steps=None gives spot its own independent path, so futures carry no information.
    """
    rng = np.random.default_rng(seed)
    n = minutes * 60_000 // step
    start = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp() * 1000)
    walk = lambda: 1_000_000 + np.cumsum(rng.integers(-30, 31, n + 50))
    futures = walk()
    spot = walk() if lag_steps is None else np.roll(futures, lag_steps)
    out = {}
    for name, path in (("SPOT", spot[50:]), ("SWAP", futures[50:])):
        lines = []
        for i, mid in enumerate(path.tolist()):
            sizes = rng.uniform(0.02, 2, 12)
            lines.append(message(data.INSTRUMENTS[name], start + i * step + 3, "snapshot",
                                 [(mid - 1 - k, sizes[k]) for k in range(6)], [(mid + 1 + k, sizes[6 + k]) for k in range(6)]))
        out[name] = lines
    return out


@pytest.fixture
def synthetic(tmp_path, monkeypatch):
    """Write sample files for invented days, through the real engine."""
    monkeypatch.setattr(data, "SAMPLES", tmp_path / "samples")

    def make(days, lag_steps, seed=1, strict=(False,)):
        for i, day in enumerate(days):
            for name, lines in market(day, lag_steps, seed + i).items():
                for s in strict:
                    signals, fills, _ = data.run_engine(io.BytesIO(b"".join(lines)), data.INSTRUMENTS[name],
                                                        order=data.ORDER if name == "SPOT" else 0,
                                                        options=["strict"] if s else [])
                    data.save_samples(day, name, s, signals, fills)
    return make
