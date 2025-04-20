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
    assert [r[:-1] for r in got] == [r[:-1] for r in want_signals]
    assert np.allclose([r[-1] for r in got], [r[-1] for r in want_signals], rtol=0, atol=1e-9)
    assert quality["messages"] == len(lines)
    return got


def messy_stream(seed):
    """Irregular times, exact grid hits, equal timestamps, deletions, locked books and thin depth."""
    rng = np.random.default_rng(seed)
    ts, lines = 1_000, []
    for i in range(4000):
        if i:
            ts += int(rng.choice([0, 1, 10, 50, 100, 1500], p=[.2, .2, .3, .2, .09, .01]))
            if rng.random() < .05:
                ts = max(ts, -(-ts // 50) * 50)
        mid = 100_000 + int(rng.integers(-3, 4))
        snapshot = i == 0 or rng.random() < .01
        n = 8 if snapshot else int(rng.integers(0, 4))
        size = lambda: 0 if not snapshot and rng.random() < .4 else round(float(rng.uniform(.00001, .006)), 8)
        bids = [(mid - 1 - int(k), size()) for k in rng.choice(10, n, replace=False)]
        asks = [(mid + 1 + int(k), size()) for k in rng.choice(10, n, replace=False)]
        lines.append(message("BTC-USDT", ts, "snapshot" if snapshot else "update", bids, asks))
    return lines


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_messy_streams_match(seed, strict):
    rows = compare(messy_stream(seed), strict)
    valid = data.SIGNAL.index("valid")
    assert {r[valid] for r in rows} == {0, 1}, "the test should exercise broken books too"


def test_map_book_matches():
    compare(messy_stream(4), False, "map")


@pytest.mark.skipif(not PILOT.exists(), reason="pilot archive not downloaded")
@pytest.mark.parametrize("strict", [False, True])
def test_real_data_matches(strict):
    with tarfile.open(PILOT) as tar:
        lines = list(itertools.islice(tar.extractfile(tar.next()), 40_000))
    assert sum(r[4] for r in compare(lines, strict)) > 100


@pytest.mark.parametrize("tail", [b'{"instId":"BTC-USDT","action":"up', b"garbage\n"])
def test_damaged_input_is_rejected(tail):
    good = message("BTC-USDT", 1000, "snapshot", [(999, 1)], [(1001, 1)])
    with pytest.raises(RuntimeError):
        data.run_engine(io.BytesIO(good + tail), "BTC-USDT")


def test_last_line_needs_no_newline():
    lines = messy_stream(5)
    whole, bare = (data.run_engine(io.BytesIO(x), "BTC-USDT") for x in (b"".join(lines), b"".join(lines).rstrip(b"\n")))
    assert whole[2] == bare[2] and all(np.array_equal(whole[0][k], bare[0][k]) for k in whole[0])
