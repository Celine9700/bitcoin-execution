import importlib.util
import io
import json
from pathlib import Path
import random
import sys

import polars as pl
import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import reference
import study

_spec = importlib.util.spec_from_file_location("execution_fixtures", HERE.parents[1] / "execution" / "tests" / "conftest.py")
_fixtures = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_fixtures)


def message(ts, action, bids, asks):
    coins = lambda side: [(price, units / 10**8) for price, units in side]
    return _fixtures.message("BTC-USDT", ts, action, coins(bids), coins(asks))


START = 300_000  # 00:05 on day zero


def flat(until=700_000, size=10**7, step=500):
    """A market that never moves: 99.9 bid, 100.1 ask, a new snapshot every half second."""
    return [message(t, "snapshot", [(999_000 - 10 * k, size) for k in range(5)], [(999_010 + 10 * k, size) for k in range(5)]) for t in range(0, until, step)]


def run(lines, scenarios, signals=()):
    return study.replay(io.BytesIO(b"".join(lines)), signals, scenarios)


def one(frame, **match):
    row = frame.filter(*(pl.col(k) == v for k, v in match.items()))
    assert len(row) == 1
    return row.row(0, named=True)


def messy(seed):
    """Prices that jump, thin levels, single updates, a silence and a broken book."""
    rng = random.Random(seed)
    mid, lines, t = 1_000_000, [], 0
    while t < 1_000_000:
        mid += rng.randint(-25, 25)
        levels = lambda sign: [(mid + sign * (1 + 7 * k), rng.randint(1, 4) * 10**6) for k in range(12)]
        if rng.random() < .3 or not lines:
            lines.append(message(t, "snapshot", levels(-1), levels(1)))
            last = mid
        else:  # change a few prices near the last snapshot, sometimes to zero, sometimes across the other side
            side = [(last + 1 + 7 * rng.randrange(12), rng.randint(0, 3) * 10**6) for _ in range(2)]
            under = [(last - 1 - 7 * rng.randrange(12), rng.randint(0, 3) * 10**6) for _ in range(2)]
            if rng.random() < .03:
                under.append((last + 30, 10**6))
            lines.append(message(t, "update", list(dict(under).items()), list(dict(side).items())))
        t += rng.choice([40, 200, 350, 900]) if rng.random() > .02 else 7000
    return lines


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_cpp_matches_the_python_version(seed):
    lines, rng = messy(seed), random.Random(seed)
    scenarios = {"a": (150_000_000, 50, 150_000_000), "b": (600_000_000, 250, 300_000_000)}
    signals = [(t, rng.random() < .5, rng.random() < .5) for t in range(0, 1_000_000, 5000) if rng.random() < .9]
    frame = run(lines, [f"{k}:{':'.join(map(str, v))}" for k, v in scenarios.items()], signals)
    states, waits = reference.books(lines), {t: (a, b) for t, a, b in signals}
    assert len(frame) >= 12 and frame["partial"].sum() > 10 and frame["halted"].sum() > 0 and frame["limited"].sum() > 0
    for row in frame.iter_rows():
        scenario, policy, side, start, *rest = row
        assert tuple(rest) == reference.order(states, start, policy, side == "buy", *scenarios[scenario], waits), row[:4]


def test_quiet_market_by_hand():
    frame = run(flat(), ["x:30000000:50:30000000"], [(START, True, False)])
    buy = lambda p: one(frame, policy=p, side="buy", start=START)
    # 0.3 BTC against 0.1 displayed at each of five prices, all within one basis point (99 ticks).
    assert (buy("immediate")["children"], buy("immediate")["notional"]) == (1, 10**7 * (999_010 + 999_020 + 999_030))
    slices = buy("equal_slices")
    assert (slices["children"], slices["partial"], slices["last_fill_ms"]) == (30, 0, 290_050) and slices["notional"] == 3 * 10**7 * 999_010
    # The signal delays the first buy by one slot and leaves the sell alone.
    assert buy("signal")["notional"] == slices["notional"] and buy("signal")["children"] == 30
    priced = study.priced(frame)
    half_spread = 1e4 * 5 / 999_005
    assert one(priced, policy="equal_slices", side="sell", start=START)["cost"] == pytest.approx(half_spread + 1 - half_spread / 1e4)


def test_position_limit_and_shortfall():
    frame = study.priced(run(flat(), ["x:30000000:50:24000000"]))
    for row in frame.filter(pl.col("start") == START).iter_rows(named=True):
        assert row["share"] == pytest.approx(0.8) and row["limited"] > 0
        assert row["cost"] == pytest.approx(0.8 * (row["slippage"] + 1) + 0.2 * 10, abs=1e-3)


def test_displayed_size_is_used_once():
    # One snapshot, then updates far from the best price. Only 0.5 BTC is ever for sale.
    lines = [flat(1)[0]] + [message(t, "update", [(900_000, t)], []) for t in range(500, 700_000, 500)]
