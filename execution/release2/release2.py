"""Release 2: six later weeks of BTC, then the same frozen policy on ETH.

  python release2.py prepare dev     stream and replay the training and validation days
  python release2.py develop         fit and select, write reports/development.json
  python release2.py freeze          lock code, protocol, data and models
  python release2.py prepare test    stream and replay the locked BTC and ETH days
  python release2.py test            open the locked days, once
  python release2.py secondary       delays, placebo and volatility, after the test

Release 1's code is imported and never edited. Raw files are replayed as they download
and are not stored. An interrupted run continues where it stopped.
"""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import hashlib
from http.client import HTTPException
import json
from pathlib import Path
import sys
import tarfile
import time
from urllib.request import urlopen

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import data
import model
import study

PROTOCOL = json.loads((HERE / "protocol.json").read_text(encoding="utf-8"))
REPORTS = HERE / "reports"
SAMPLES = HERE / "cache" / "samples"
MANIFEST = HERE / "manifest.json"
MARKETS = {"SPOT": "spot", "SWAP": "swap"}
PAIR = ("spot_ridge", "spot_swap_ridge")
read_day, btc_order = data.load, data.ORDER


def save(path, value):
    path.parent.mkdir(exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    part.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dates(split):
    first, last = (datetime.fromisoformat(d) for d in PROTOCOL["dates_inclusive"][split])
    return [(first + timedelta(i)).date().isoformat() for i in range((last - first).days + 1)]


def order_units(asset):
    return round(float(PROTOCOL["assets"][asset]["order_coins"]) * 1e8)


def use(asset):
    """Point release 1's code at one asset."""
    data.ORDER = order_units(asset)
    data.SAMPLES = SAMPLES / asset
    names = [HERE / "build" / f"engine_{asset}{end}" for end in (".exe", "")]
    data.engine = lambda: next(p for p in names if p.exists())
    ratio = data.ORDER / btc_order

    def load(day, market, strict=False):
        signals, fills = read_day(day, market, strict)
        if market == "SPOT":
            for table in signals.values():
                for side in ("bid_depth", "ask_depth"):
                    table[side] = table[side] / ratio
        return signals, fills
    data.load = load


class Hashed:
    """A download that is hashed and counted while something else reads it."""

    def __init__(self, stream):
        self.stream, self.sha, self.size, self.error = stream, hashlib.sha256(), 0, None

    def read(self, n=-1):
        try:
            block = self.stream.read(n)
        except Exception as e:
            self.error = e  # the engine wrapper swallows read errors, so remember this one
            raise
        self.sha.update(block)
        self.size += len(block)
        return block


def replay(source, day, asset, market):
    """Replay one archive into a sample file and return the engine's counts."""
    with tarfile.open(fileobj=source, mode="r|gz", bufsize=1 << 20) as tar:
        member = tar.next()
        if not member or not member.isfile() or not member.name.endswith(".data"):
            raise ValueError("Unexpected archive structure")
        signals, fills, quality = data.run_engine(tar.extractfile(member), PROTOCOL["assets"][asset][MARKETS[market]],
                                                  order=data.ORDER if market == "SPOT" else 0)
    start = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp() * 1000)
    if not (start <= quality["first_ts"] <= start + 60_000 and start + 86_340_000 <= quality["last_ts"] < start + 86_400_000):
        raise ValueError(f"Does not cover the day: {quality}")
    data.save_samples(day, market, False, signals, fills)
    return quality


def fetch(job):
    """Manifest entry for one archive. A file is only rejected once every byte of it has arrived."""
    day, asset, market = job
    instrument = PROTOCOL["assets"][asset][MARKETS[market]]
    url = PROTOCOL["source"].format(compact=day.replace("-", ""), day=day, instrument=instrument)
    for attempt in range(5):
        try:
            with urlopen(url, timeout=120) as response:
                source = Hashed(response)
                try:
                    result = replay(source, day, asset, market)
                except (RuntimeError, ValueError, tarfile.TarError, EOFError) as e:
                    result = {"rejected": str(e).strip()}
                if source.error:
                    raise source.error
                while source.read(1 << 20):
                    pass  # the digest covers the whole file, including anything after the archive's end
                if source.size == int(response.headers["Content-Length"]):
                    return {"sha256": source.sha.hexdigest(), "bytes": source.size, **result}
                print(day, instrument, "was cut short, retrying", flush=True)
        except (OSError, HTTPException) as e:
            print(day, instrument, "retrying after", e, flush=True)
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Could not download {url}")


def prepare(assets, days):
    for asset in assets:
        use(asset)
        manifest = read(MANIFEST) if MANIFEST.exists() else {}
        jobs = [(d, asset, m) for d in days for m in MARKETS if f"{asset} {d} {m}" not in manifest]
        with ThreadPoolExecutor(5) as pool:  # leaves most of the machine free
            for job, entry in zip(jobs, pool.map(fetch, jobs)):
                day, _, market = job
                manifest[f"{asset} {day} {market}"] = entry
                save(MANIFEST, manifest)
                print(asset, day, market, entry.get("rejected") or f"{entry['messages']:,} messages, longest gap {entry['max_gap']} ms",
                      flush=True)


def usable(asset, days):
    manifest = read(MANIFEST)
    return [d for d in days if not any("rejected" in manifest[f"{asset} {d} {m}"] for m in MARKETS)]


def develop():
    if (REPORTS / "frozen.json").exists():
        raise SystemExit("Frozen. Development results may no longer change.")
    use("BTC")
    log = []
    train, validation = (study.load(usable("BTC", dates(s))) for s in ("train", "validation"))
    models = study.train_both(train, validation, log)
    volatility = np.concatenate([d.x["spot_ridge"]["volatility_60s"][0][d.usable] for d in train])
    report = {"trials": log, "models": models, "volatility_limits_bp": np.quantile(volatility, [1 / 3, 2 / 3]).tolist(),
              "training": model.score(train, models), "validation": model.score(validation, models)}
    save(REPORTS / "development.json", report)
    study.show(report["validation"], "Validation, used for selection")


def fingerprint():
    return study.fingerprint() | study.digest([HERE / "release2.py", HERE / "protocol.json"]) | {
        "release2/" + k: v for k, v in study.digest([HERE / "CMakeLists.txt"]).items()}


def freeze():
    if (REPORTS / "frozen.json").exists():
        raise SystemExit("Already frozen.")
    development = read(REPORTS / "development.json")
    save(REPORTS / "frozen.json", {
        "frozen_utc": datetime.now(UTC).isoformat(timespec="seconds"), "files": fingerprint(),
        "development_data": {k: v["sha256"] for k, v in read(MANIFEST).items()},
        "volatility_limits_bp": development["volatility_limits_bp"], "models": development["models"]})


def frozen():
    if not (REPORTS / "frozen.json").exists():
        raise SystemExit("Freeze first.")
    lock = read(REPORTS / "frozen.json")
    now = fingerprint() | {k: v["sha256"] for k, v in read(MANIFEST).items()}
    changed = [k for k, v in (lock["files"] | lock["development_data"]).items() if now.get(k) != v]
    if changed:
        raise SystemExit(f"Changed since the freeze: {', '.join(changed)}")
    return lock


def resample(values, block, draws=10_000, seed=20261224):
    """Means of moving-block bootstrap samples of daily values."""
    values, n = np.asarray(values, float), len(values)
    if not (n and np.isfinite(values).all()):
        raise ValueError("Daily values must exist and be finite")
    if not (isinstance(block, int) and 1 <= block <= n):
        raise ValueError(f"A block of {block} days does not fit {n} days")
    starts = np.random.default_rng(seed).integers(0, n - block + 1, (draws, -(-n // block)))
    return values[(starts[..., None] + np.arange(block)).reshape(draws, -1)[:, :n]].mean(axis=1)


def estimate(values, block=3):
    """Mean, 95% interval and two-sided p-value for a mean of zero."""
    draws, mean = resample(values, block), float(np.mean(values))
    p = (1 + int((np.abs(draws - mean) >= abs(mean)).sum())) / (1 + len(draws))
    return {"mean_bp": mean, "low_bp": float(np.quantile(draws, .025)), "high_bp": float(np.quantile(draws, .975)),
            "p": p, "days": len(values), "days_above_zero": int((np.asarray(values) > 0).sum())}


def holm(ps):
    order, out, worst = np.argsort(ps), [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        worst = max(worst, min(1.0, (len(ps) - rank) * ps[i]))
        out[i] = worst
    return out


def verdict(e, hurdle=PROTOCOL["primary"]["useful_saving_bp"]):
    return "useful" if e["low_bp"] > hurdle else "not useful" if e["high_bp"] < hurdle else "inconclusive"


def daily(report, worse, better):
    """Saving of `better` over `worse` on each day."""
    return [r["mean_cost_bp"][worse] - r["mean_cost_bp"][better] for r in report["days"].values()]


def test():
    lock = frozen()
    if (REPORTS / "test.json").exists():
        raise SystemExit("The test days were already opened. They are evaluated once.")
    out, family = {"opened_utc": datetime.now(UTC).isoformat(timespec="seconds")}, []
    for asset in PROTOCOL["assets"]:
        days = usable(asset, dates("test"))
        use(asset)
        report = model.score(study.load(days), lock["models"])
        out[asset] = {"excluded_days": sorted(set(dates("test")) - set(days)), "score": report,
                      "futures": estimate(daily(report, *PAIR)), "spot_model": estimate(daily(report, "immediate", "spot_ridge"))}
    primary = out["BTC"]["futures"]
    out["verdict"] = verdict(primary)
    out["other_block_days"] = {b: estimate(daily(out["BTC"]["score"], *PAIR), b) for b in PROTOCOL["block_days_sensitivity"]}
    family = [out["BTC"]["spot_model"], out["ETH"]["futures"], out["ETH"]["spot_model"]]
    for e, p in zip(family, holm([e["p"] for e in family])):
        e["p_holm"] = p
    save(REPORTS / "test.json", out)
    show(out)


def show(out):
    for asset in PROTOCOL["assets"]:
        study.show({**out[asset]["score"], "days": {}}, asset)
        for name in ("futures", "spot_model"):
            e = out[asset][name]
            print(f"  {name:10} {e['mean_bp']:+.4f} bp, 95% {e['low_bp']:+.4f} to {e['high_bp']:+.4f}, "
                  f"{e['days_above_zero']} of {e['days']} days, p {e.get('p_holm', e['p']):.4f}")
    print("Futures data on BTC:", out["verdict"])


def by_volatility(asset, lock):
    """Mean saving from futures data in calm, middle and wild minutes. Decisions weigh equally."""
    use(asset)
    models = {m["policy"]: m for m in lock["models"]}
    saving, group = [], []
    for d in study.load(usable(asset, dates("test"))):
        (a, fa), (b, fb) = (model.outcome(d, p, models[p]) for p in PAIR)
        rows = d.scorable & ((fa == 1) & (fb == 1)).all(axis=0)
        saving.append((a - b).mean(axis=0)[rows])
        group.append(np.searchsorted(lock["volatility_limits_bp"], d.x["spot_ridge"]["volatility_60s"][0][rows]))
    saving, group = np.concatenate(saving), np.concatenate(group)
    return [{"group": name, "decisions": int((group == i).sum()), "saving_bp": float(saving[group == i].mean())}
            for i, name in enumerate(("calm", "middle", "wild"))]


def placebo_day(day, before):
    """Futures data from the day before, trading at once when that day's spot price was broken or old.

    Release 1 checked only the futures side of the borrowed day, not the spot price it is compared with.
    """
    d, delay = study.load([day], swap_day=before)[0], data.T["spot_feed_delay"]
    shift = int((np.datetime64(day) - np.datetime64(before)) / np.timedelta64(1, "ms"))
    then = d.t - shift
    spot = model.pick(data.load(before, "SPOT")[0][delay], then)
    d.fallback |= (spot["valid"] == 0) | (then - delay - spot["source_ts"] > model.MAX_AGE)
    return d


def refit(job):
    """Fit and score with other delays, or with futures data from the day before."""
    use("BTC")
    splits = [usable("BTC", dates(s)) for s in ("train", "validation", "test")]
    if job == "placebo":
        before = lambda d: (datetime.fromisoformat(d) - timedelta(1)).date().isoformat()
        build = lambda days: [placebo_day(d, before(d)) for d in days if before(d) in days]
    else:
        build = lambda days: study.load(days, spot_delay=job[0], swap_delay=job[1])
    fitted = study.train_both(build(splits[0]), build(splits[1]), [])
    e = estimate(daily(model.score(build(splits[2]), fitted), *PAIR))
    return e if job == "placebo" else {"spot_delay_ms": job[0], "swap_delay_ms": job[1], **e}


def secondary():
    lock = frozen()
    if not (REPORTS / "test.json").exists():
        raise SystemExit("Open the test days first.")
    out = {"volatility": {a: by_volatility(a, lock) for a in PROTOCOL["assets"]}}
    jobs = ["placebo"] + [(a, b) for a in data.FEED_DELAYS for b in data.FEED_DELAYS]
    with ProcessPoolExecutor(4) as pool:
        out["placebo"], *out["delay_grid"] = pool.map(refit, jobs)
    save(REPORTS / "secondary.json", out)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["prepare", "dev"]:
        prepare(["BTC"], dates("train") + dates("validation"))
    elif args == ["prepare", "test"]:
        frozen()
        prepare(PROTOCOL["assets"], dates("test"))
    elif len(args) == 1 and args[0] in ("develop", "freeze", "test", "secondary"):
        globals()[args[0]]()
    else:
        raise SystemExit(__doc__)
