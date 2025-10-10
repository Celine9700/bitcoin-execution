import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]
import data
import model
import release2 as r
import study

DAYS = ["2026-01-05", "2026-01-06", "2026-01-07"]


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.setattr(r, "SAMPLES", tmp_path)
    for name in ("ORDER", "SAMPLES", "engine", "load"):
        monkeypatch.setattr(data, name, getattr(data, name))


def book(asset, day, seed=1, minutes=1440, step=20_000, lead=2):
    """A whole day of messages. Spot copies futures `lead` messages later. Prices are in ticks."""
    rng = np.random.default_rng(seed)
    n, start = minutes * 60_000 // step, int(np.datetime64(day, "ms").astype(int))
    path = 200_000 + np.cumsum(rng.integers(-30, 31, n + lead))
    names, digits = r.PROTOCOL["assets"][asset], r.PROTOCOL["assets"][asset]["price_decimals"]
    unit = r.order_units(asset) / 1e8
    out = {}
    for market, mids in (("SPOT", path[:n]), ("SWAP", path[lead:])):
        sizes = np.random.default_rng(seed + (market == "SWAP")).integers(1, 90, (n, 2, 6))
        side = lambda i, k, sign: [[f"{(mids[i] + sign * (1 + j)) / 10**digits:.{digits}f}", f"{sizes[i, k, j] * unit:.8f}", "1"]
                                   for j in range(6)]
        out[market] = b"\n".join(json.dumps(
            {"instId": names[market.lower()], "action": "snapshot", "ts": str(start + i * step + 3), "asks": side(i, 0, 1),
             "bids": side(i, 1, -1)}, separators=(",", ":")).encode() for i in range(n))
    return out


def archive(content, name="book.data"):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as tar:
        info = tarfile.TarInfo(name)
        info.size = len(content)
        tar.addfile(info, io.BytesIO(content))
    return raw.getvalue()


def prepared(asset, step=500):
    r.use(asset)
    for i, day in enumerate(DAYS):
        for market, content in book(asset, day, seed=10 * i, minutes=30, step=step).items():
            signals, fills, _ = data.run_engine(io.BytesIO(content), r.PROTOCOL["assets"][asset][market.lower()],
                                                order=data.ORDER if market == "SPOT" else 0)
            data.save_samples(day, market, False, signals, fills)
    return study.load(DAYS)


def test_eth_in_matched_units_looks_exactly_like_btc():
    # The same ticks, and sizes counted in orders: every feature and cost must agree.
    btc = prepared("BTC")
    models = study.train_both(btc[:1], btc[1:2], [])
    btc_score = model.score(btc[2:], models)
    eth = prepared("ETH")
    for a, b in zip(btc, eth):
        assert len(a.t) > 100
        for name, values in a.x["spot_swap_ridge"].items():
            assert np.allclose(values, b.x["spot_swap_ridge"][name], rtol=1e-6, atol=1e-6), name
    assert model.score(eth[2:], models)["mean_cost_bp"] == pytest.approx(btc_score["mean_cost_bp"], abs=1e-6)


def test_btc_engine_refuses_eth_prices():
    r.use("BTC")
    line = b'{"instId":"BTC-USDT","action":"snapshot","ts":"1000","asks":[["2000.01","1","1"]],"bids":[["2000.00","1","1"]]}'
    with pytest.raises(RuntimeError, match="finer"):
        data.run_engine(io.BytesIO(line), "BTC-USDT")


def serve(monkeypatch, bodies):
    calls = iter(bodies)

    def opened(url, timeout):
        body, length = next(calls)
        response = io.BytesIO(body)
        response.headers = {"Content-Length": str(length)}
        return response
    monkeypatch.setattr(r, "urlopen", opened)
    monkeypatch.setattr(r.time, "sleep", lambda s: None)


def test_downloads(monkeypatch):
    r.use("ETH")
    job = DAYS[0], "ETH", "SPOT"
    good = archive(book("ETH", DAYS[0])["SPOT"]) + gzip.compress(b"")  # bytes after the archive count too
    # Cut in the middle, then cut only after the last message, where the replay itself sees nothing wrong.
    serve(monkeypatch, [(good[: len(good) // 2], len(good)), (good[:-5], len(good)), (good, len(good))])
    entry = r.fetch(job)
    assert entry["sha256"] == hashlib.sha256(good).hexdigest() and entry["messages"] == 4320
    assert len(data.load(DAYS[0], "SPOT")[0][50]["t"]) > 17_000

    short, bad = archive(book("ETH", DAYS[0], minutes=60)["SPOT"]), archive(b"garbage")
    serve(monkeypatch, [(short, len(short)), (bad, len(bad))])
    assert "cover" in r.fetch(job)["rejected"]
    assert "layout" in r.fetch(job)["rejected"]


def test_a_lost_connection_is_not_the_end_of_a_file(monkeypatch):
    r.use("ETH")
    good = archive(book("ETH", DAYS[0])["SPOT"])

    class Drops(io.BytesIO):
        def read(self, n=-1):
            block = super().read(min(n, 100_000) if n > 0 else n)
            if not block:
                raise ConnectionResetError("lost")
            return block
    broken, whole = Drops(good[: len(good) // 2]), io.BytesIO(good)
    for x in (broken, whole):
        x.headers = {"Content-Length": str(len(good))}
    calls = iter([broken, whole])
    monkeypatch.setattr(r, "urlopen", lambda url, timeout: next(calls))
    monkeypatch.setattr(r.time, "sleep", lambda s: None)
    assert r.fetch((DAYS[0], "ETH", "SPOT"))["messages"] == 4320


def test_placebo_trades_at_once_when_the_borrowed_spot_price_is_bad(monkeypatch):
    prepared("BTC")
    normal, borrowed = r.placebo_day(DAYS[1], DAYS[0]), data.load

    def damaged(day, market, strict=False):
        signals, fills = borrowed(day, market, strict)
        if (day, market) == (DAYS[0], "SPOT"):
            signals[50]["valid"][-3] = 0
            signals[50]["source_ts"][-5] -= 2000
        return signals, fills
    monkeypatch.setattr(data, "load", damaged)
    changed = r.placebo_day(DAYS[1], DAYS[0]).fallback ^ normal.fallback
    assert changed.sum() == 2 and not normal.fallback.any()


def test_bootstrap_interval_covers_about_as_often_as_it_says():
    rng = np.random.default_rng(3)
    hits = 0
    for _ in range(300):
        noise = rng.normal(size=43)
        e = np.quantile(r.resample(1 + noise[1:] + .5 * noise[:-1], 3, 1000), [.025, .975])
        hits += e[0] <= 1 <= e[1]
    assert .85 < hits / 300 < .97
    assert len(set(r.resample([1, 1, 1, 1], 3))) == 1


@pytest.mark.parametrize("values, block", [([float("nan"), 1, 2, 3], 3), ([1, float("inf"), 2], 1), ([], 1),
                                           ([1, 2], 3), ([1, 2, 3], 0), ([1, 2, 3], 1.5)])
def test_bootstrap_refuses_what_it_cannot_answer(values, block):
    with pytest.raises(ValueError):
        r.estimate(values, block)


def test_p_value_holm_and_verdict():
    rng = np.random.default_rng(1)
    assert r.estimate(rng.normal(1, .5, 42))["p"] < .001 and r.estimate(rng.normal(0, 1, 42))["p"] > .05
    assert r.holm([.01, .04, .03]) == pytest.approx([.03, .06, .06])
    assert [r.verdict({"low_bp": a, "high_bp": b}) for a, b in ((.03, .05), (-.01, .01), (.01, .03))] == [
        "useful", "not useful", "inconclusive"]


def test_dates_do_not_overlap_each_other_or_release_1():
    groups = [set(r.dates(s)) for s in ("train", "validation", "test")] + [set(study.TRAIN + study.VALIDATION + study.HOLDOUT)]
    assert [len(g) for g in groups] == [30, 14, 42, 7] and len(set.union(*groups)) == 93
