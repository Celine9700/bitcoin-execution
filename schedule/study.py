"""Three ways to work the same five-minute bitcoin orders.

  python study.py run       fit the signal, replay the seven days, write cache/<day>.csv
  python study.py report    compare the policies, write reports/results.json

Needs the walk-forward inputs (../walkforward/pipeline.py) and release 1's raw spot archives.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "walkforward"))
import pipeline
import walk

PROTOCOL = json.loads((HERE / "protocol.json").read_text(encoding="utf-8"))
CACHE, REPORTS = HERE / "cache", HERE / "reports"
UNIT = 100_000_000
SLOT = 1000 * PROTOCOL["slot_seconds"]
POLICIES = list(PROTOCOL["policies"])
GROUP = ["scenario", "policy", "side", "start"]


def scenario_arguments():
    return [f"{name}:{round(s['btc'] * UNIT)}:{s['order_delay_ms']}:{round(s['btc'] * s['position_limit'] * UNIT)}"
            for name, s in PROTOCOL["scenarios"].items()]


def program():
    return next(p for p in (HERE / "build" / "schedule.exe", HERE / "build" / "schedule") if p.exists())


def replay(stream, signals, scenarios, instrument="BTC-USDT"):
    """Feed raw lines to the simulator. A failed read is an error even if the simulator ends cleanly."""
    with tempfile.TemporaryDirectory() as folder:
        out, err, file = (Path(folder) / n for n in ("out", "err", "signals"))
        file.write_text("".join(f"{t} {int(a)} {int(b)}\n" for t, a, b in signals), encoding="ascii")
        failure = None
        with out.open("wb") as o, err.open("wb") as e, subprocess.Popen([program(), instrument, file, *scenarios], stdin=subprocess.PIPE, stdout=o, stderr=e) as p:
            try:
                shutil.copyfileobj(stream, p.stdin, 1 << 20)
                p.stdin.close()
            except OSError as problem:
                failure = problem
        if p.returncode:
            raise RuntimeError(err.read_text()) from failure
        if failure:
            raise failure
        return pl.read_csv(out.read_bytes())


def later_price(day, cache=pipeline.CACHE):
    """Price paid one slot later minus price paid now, in bp of the price now. Buys first, NaN where unknown."""
    at_once = pl.read_parquet(cache / "raw" / "fill" / f"{day}-SPOT.parquet").filter((pl.col("wait") == pipeline.WAITS[0]) & (pl.col("valid") == 1))
    out = {}
    for side, sign in (("buy", 1), ("sell", -1)):
        price = at_once.filter(pl.col(f"{side}_filled") == pipeline.ORDER).select("t", price=pl.col(f"{side}_notional") / pl.col(f"{side}_filled"))
        joined = price.join(price.with_columns(t=pl.col("t") - SLOT), on="t", suffix="_later").select("t", change=sign * 1e4 * (pl.col("price_later") / pl.col("price") - 1))
        out[side] = joined
    return out


def training_rows(day):
    d = walk.Day(day)
    later = later_price(day)
    times = pl.DataFrame({"t": d.t})
    y = np.concatenate([times.join(later[s], on="t", how="left", maintain_order="left")["change"].fill_null(np.nan).to_numpy() for s in ("buy", "sell")])
    keep = np.isfinite(y) & ~np.tile(d.fallback, 2)
    return d.x[keep], y[keep]


def fit():
    parts = [training_rows(d) for d in pipeline.between(*PROTOCOL["signal_model"]["train"])]
    return walk.Ridge(np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts]), PROTOCOL["signal_model"]["penalty"])


def waiting(model, day):
    d = walk.Day(day)
    wait = walk.decide(model, d.x) & ~d.fallback
    return list(zip(d.t.tolist(), wait[0], wait[1]))


def simulate(day, model):
    source = json.loads((HERE.parent / "execution" / "manifest.json").read_text(encoding="utf-8"))[f"{day} SPOT"]
    path = HERE.parent / "execution" / "cache" / "raw" / source["url"].split("/")[-1]
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != source["sha256"]:
            raise ValueError(f"{path.name} is not the file release 1 used")
    with tarfile.open(path, "r|gz") as tar:
        frame = replay(tar.extractfile(tar.next()), waiting(model, day), scenario_arguments())
    CACHE.mkdir(exist_ok=True)
    frame.write_csv(CACHE / f"{day}.csv")
    print(day, len(frame), "simulated orders", flush=True)


def run():
    model = fit()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda d: simulate(d, model), pipeline.between(*PROTOCOL["test"])))


def priced(frame):
    """Cost of each order in bp of the price at its start, with fee and the penalty for what did not fill."""
    sign = pl.when(pl.col("side") == "buy").then(1.0).otherwise(-1.0)
    mid, share = pl.col("mid2") / 2, pl.col("filled") / pl.col("size")
    slip = pl.when(pl.col("filled") > 0).then(sign * (pl.col("notional") / pl.col("filled") / mid - 1) * 1e4).otherwise(0.0)
    fee = PROTOCOL["fee_bp"] * pl.when(pl.col("filled") > 0).then(pl.col("notional") / pl.col("filled") / mid).otherwise(0.0)
    return frame.with_columns(share=share, slippage=slip, cost=share * (slip + fee) + (1 - share) * PROTOCOL["unfilled_penalty_bp"])


def summary(orders):
    cost = np.sort(orders["cost"].to_numpy())
    worst = lambda q: float(cost[-max(1, int(len(cost) * q)):].mean())
