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
TIMING = json.loads((HERE.parent / "week1-protocol.json").read_text(encoding="utf-8"))["timing_ms"]
CACHE = HERE / "cache"
MAX_AGE = TIMING["maximum_source_age_at_cutoff"]
WAITS = [TIMING["calculation_and_transit"] + w for w in TIMING["action_wait"]]
ORDER = 1_000_000  # 0.01 BTC in units of 1e-8
DELAY = TIMING["spot_feed_delay"]
DELAYS = [DELAY] + [DELAY + a for a in PROTOCOL["secondary"]["added_age_ms"]]
KEYS = ["t", "side", "delay"]
OUTCOMES = ["fallback", "scorable", "cost_now", "cost_later", "cost_split", "filled_now", "filled_later", "filled_split"]


def between(first, last):
    a, b = datetime.fromisoformat(first), datetime.fromisoformat(last)
    return [(a + timedelta(i)).date().isoformat() for i in range((b - a).days + 1)]


def sources():
    """Sample folder for each day, in date order."""
    old, new = EXECUTION / "cache" / "samples", EXECUTION / "release2" / "cache" / "samples" / "BTC"
    spans = [("2026-09-01", "2026-09-30", new), ("2026-10-05", "2026-10-11", old),
             ("2026-10-12", "2026-10-25", new), ("2026-11-01", "2026-12-12", new)]
    return {d: folder for a, b, folder in spans for d in between(a, b)}


def write(frame, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    frame.write_parquet(part, compression="zstd")
    part.replace(path)


def convert(day, folder, cache):
    for market in ("SPOT", "SWAP"):
        with np.load(folder / f"{day}-{market}.npz") as z:
            for prefix, name in (("S_", "signal"), ("X_", "fill")):
                columns = {k[2:]: z[k] for k in z.files if k.startswith(prefix)}
                if len(columns["t"]):  # futures have no fills
                    frame = pl.DataFrame(columns).select(pl.lit(day).alias("day"), pl.lit(market).alias("market"), pl.all())
                    write(frame, cache / "raw" / name / f"{day}-{market}.parquet")


def one_book(name, delay):
    """Inputs from one book. Names carry the market, and `sign` flips them for sells later."""
    past = lambda column: 1e4 * (pl.col("mid2") - pl.col(column)) / pl.col(column)
    skew = lambda a, b: (pl.col(a) - pl.col(b)) / (pl.col(a) + pl.col(b))
    return [skew("bid_qty", "ask_qty").alias(f"side_x_{name}_skew_top"), skew("bid_depth", "ask_depth").alias(f"side_x_{name}_skew_5"),
            past("mid2_100ms").alias(f"side_x_{name}_return_100ms"), past("mid2_1s").alias(f"side_x_{name}_return_1s"),
            ((pl.col("t") - delay - pl.col("source_ts")) / 1000).alias(f"{name}_age"),
            ((pl.col("valid") == 0) | (pl.col("t") - delay - pl.col("source_ts") > MAX_AGE)).alias(f"{name}_broken")]


def inputs(day, cache, delays=DELAYS):
    """Every row uses data from no later than t - delay, apart from the outcome columns."""
    raw = lambda table, market: pl.scan_parquet(cache / "raw" / table / f"{day}-{market}.parquet")
    fills = raw("fill", "SPOT")
    paid = fills.filter(pl.col("wait") == WAITS[0]).join(fills.filter(pl.col("wait") == WAITS[1]), on="t", suffix="_later")
    benchmark = raw("signal", "SPOT").filter(pl.col("delay") == DELAY).select("t", scorable=pl.col("valid") == 1, mid=pl.col("mid2") / 2)
    parts = []
    for delay in delays:
        seen = lambda market: raw("signal", market).filter((pl.col("delay") == delay) & (pl.col("warm") == 1))
        spot = seen("SPOT").select(
            "t", *one_book("spot", delay), "bid_depth", "ask_depth", "mid2", "mid2_1s",
            spread=1e4 * (pl.col("ask") - pl.col("bid")) / (pl.col("mid2") / 2), volatility_60s="vol_bp")
        swap = seen("SWAP").select("t", *one_book("swap", delay), swap_mid2="mid2", swap_mid2_1s="mid2_1s")
        both = spot.join(swap, on="t").join(benchmark, on="t").join(paid, on="t")
        for sign, side, other, take, stand in ((1.0, "buy", "sell", "ask_depth", "bid_depth"), (-1.0, "sell", "buy", "bid_depth", "ask_depth")):
            def cost(prefix, suffix, want):
                filled = pl.col(f"{prefix}{side}_filled{suffix}")
                price = pl.col(f"{prefix}{side}_notional{suffix}") / filled
                return pl.when(filled > 0).then(sign * (price - pl.col("mid")) / pl.col("mid") * 1e4).otherwise(0.0), filled / want
            (now, f0), (later, f1) = cost("", "", ORDER), cost("", "_later", ORDER)
            (half0, h0), (half1, h1) = cost("half_", "", ORDER // 2), cost("half_", "_later", ORDER // 2)
            gap = lambda a, b: 1e4 * (pl.col(a) - pl.col(b)) / pl.col(b)
            parts.append(both.select(
                "t", side=pl.lit(sign), delay=pl.lit(delay), fallback=pl.col("spot_broken") | pl.col("swap_broken"), scorable="scorable",
                cost_now=now, cost_later=later, cost_split=pl.when(h0 + h1 > 0).then((half0 * h0 + half1 * h1) / (h0 + h1)).otherwise(0.0),
                filled_now=f0, filled_later=f1, filled_split=(h0 + h1) / 2,
                spread="spread", volatility_60s="volatility_60s", spot_age="spot_age",
                depth_taken=pl.col(take).log(), depth_joined=pl.col(stand).log(),
                **{f"side_x_{m}_{k}": sign * pl.col(f"side_x_{m}_{k}") for m in ("spot", "swap") for k in ("skew_top", "skew_5", "return_100ms", "return_1s")},
                swap_age="swap_age", side_x_gap=sign * gap("swap_mid2", "mid2"),
                side_x_gap_change=sign * (gap("swap_mid2", "mid2") - gap("swap_mid2_1s", "mid2_1s"))))
    return pl.concat(parts).sort("delay", "side", "t", descending=[False, True, False]).collect()


def features(frame):
    """Input columns, with the side itself first."""
    return ["side"] + [c for c in frame.columns if c not in KEYS + OUTCOMES]


def connect(cache=CACHE):
    db = duckdb.connect()
    for name in ("signal", "fill"):
        db.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{(cache / 'raw' / name).as_posix()}/*.parquet')")
    db.execute(f"CREATE VIEW inputs AS SELECT * FROM read_parquet('{(cache / 'inputs').as_posix()}/*.parquet', filename = true)")
    return db


MORE_RULES = {
    "duplicate input": "SELECT filename, t, side, delay FROM inputs GROUP BY ALL HAVING COUNT(*) > 1",
    "input that is missing or infinite": "SELECT filename, t, side FROM inputs WHERE NOT fallback AND NOT isfinite({all})",
    "decision outside its own UTC day": "SELECT filename, t FROM inputs WHERE strftime(make_timestamp(t * 1000), '%Y-%m-%d') <> parse_filename(filename, true)",
    "outcome that runs into the next day": f"SELECT filename, t FROM inputs WHERE (t + {WAITS[1]}) // 86400000 <> t // 86400000",
    "sides without a partner": "SELECT filename, t, delay FROM inputs GROUP BY ALL HAVING SUM(side) <> 0",
}


def violations(db):
    """Release 1's rules, unchanged, then the rules for the new tables. Empty lists are a pass."""
    text = (EXECUTION / "audit.sql").read_text(encoding="utf-8")
    rules = dict(block.split("\n", 1) for block in text.split("-- name: ")[1:])
    columns = [r[0] for r in db.execute("DESCRIBE inputs").fetchall() if r[0] not in KEYS + OUTCOMES + ["filename"]]
    rules |= {k: v.replace("{all}", " + ".join(columns)) for k, v in MORE_RULES.items()}
    return {name.strip(): db.execute(query).fetchmany(5) for name, query in rules.items()}


def prepare(job):
    day, folder, cache = job
    target = cache / "inputs" / f"{day}.parquet"
    if not target.exists():
        convert(day, folder, cache)
        frame = inputs(day, cache)
        write(frame.with_columns(pl.selectors.float().exclude("side").cast(pl.Float32)), target)
    return day


def main():
    jobs = [(d, folder, CACHE) for d, folder in sources().items()]
    with ProcessPoolExecutor(6) as pool:
        days = list(pool.map(prepare, jobs))
    db = connect()
    found = violations(db)
    for name, rows in found.items():
        print("FAIL" if rows else "ok  ", name, rows[:1] or "")
    rows, fallback = db.execute(f"SELECT COUNT(*), AVG(fallback::INT) FROM inputs WHERE delay = {DELAY}").fetchone()
    print(f"{len(days)} days, {rows:,} orders, {100 * fallback:.3f}% forced to trade at once by old or broken data")
    if any(found.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    if sys.argv[1:]:
        raise SystemExit(__doc__)
    main()
