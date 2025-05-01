"""Run the frozen execution study in stages.

  python study.py prepare dev       download and replay October 5-9 (about 2.3 GB)
  python study.py develop           fit, select, write reports/development.json
  python study.py freeze            lock code, protocol, data digests and models
  python study.py prepare holdout   download and replay October 10-11 (about 0.4 GB)
  python study.py holdout           open the locked days, once
  python study.py secondary         delay grid, strict clock, fees and placebo
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import hashlib
import json
import sys

import data
import model

REPORTS = data.HERE / "reports"
FROZEN = REPORTS / "frozen.json"
POLICIES = ["spot_ridge", "spot_swap_ridge"]


def dates(split):
    first, last = (datetime.fromisoformat(d) for d in data.PROTOCOL["dates_inclusive"][split])
    return [(first + timedelta(i)).date().isoformat() for i in range((last - first).days + 1)]


TRAIN, VALIDATION, HOLDOUT = dates("train"), dates("validation"), dates("holdout")


def save(name, value):
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(paths):
    # Line endings differ between checkouts, so they are removed before hashing.
    return {p.name: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in paths}


def fingerprint():
    code = [data.HERE / n for n in ("model.py", "data.py", "study.py", "cpp/book.hpp", "cpp/engine.cpp", "CMakeLists.txt")]
    return digest(code + [data.ROOT / "week1-protocol.json", data.ROOT / "week1-sources.json"])


def prepare(which):
    days = {"dev": TRAIN + VALIDATION, "holdout": HOLDOUT}[which]
    if which == "holdout":
        check_frozen()
    jobs = [(d, m) for d in days for m in data.INSTRUMENTS]

    def one(job):
        entry = data.prepare(*job)
        data.prepare(*job, strict=True)
        print(*job, f"{entry['messages']:,} messages, longest gap {entry['max_gap']} ms,",
              f"{entry['invalid_books']} invalid books", flush=True)
        return entry
    with ThreadPoolExecutor(3) as pool:  # mostly waiting on the network and the engine
        entries = list(pool.map(one, jobs))
    manifest = data.read_manifest() | {f"{d} {m}": e for (d, m), e in zip(jobs, entries)}
    data.MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def load(days, strict=False, swap_day=None, **options):
    """swap_day takes the futures information, and the spot price it is compared with, from another day."""
    out = []
    for d in days:
        spot = data.load(d, "SPOT", strict)
        other = data.load(swap_day, "SPOT", strict) if swap_day else None
        out.append(model.Day(spot, data.load(swap_day or d, "SWAP", strict), d, swap_day=swap_day,
                             spot_at_swap=other, **options))
    return out


def train_both(train, validation, log):
    return [model.select(train, validation, p, log) for p in POLICIES]


def develop():
    if FROZEN.exists():
        raise SystemExit("The study is frozen. Development results may no longer change.")
    log = []
    train, validation = load(TRAIN), load(VALIDATION)
    models = train_both(train, validation, log)
    report = {"trials": log, "models": models, "training": model.score(train, models),
              "validation": model.score(validation, models)}
    save("development.json", report)
    show(report["validation"], "Validation, used for selection")


def freeze():
    if FROZEN.exists():
        raise SystemExit("Already frozen.")
    save("frozen.json", {"frozen_utc": datetime.now(UTC).isoformat(timespec="seconds"), "files": fingerprint(),
                         "development_data": {k: v["sha256"] for k, v in data.read_manifest().items()},
                         "models": read(REPORTS / "development.json")["models"]})
    print("Frozen. Commit reports/frozen.json before preparing the holdout.")


def check_frozen():
    if not FROZEN.exists():
        raise SystemExit("Freeze the study first.")
    frozen = read(FROZEN)
    changed = [k for k, v in fingerprint().items() if frozen["files"].get(k) != v]
    if changed:
        raise SystemExit(f"Changed since the freeze: {', '.join(changed)}")
    return frozen


def holdout():
    frozen = check_frozen()
    if (REPORTS / "holdout.json").exists():
        raise SystemExit("The holdout was already opened. It is evaluated once.")
    report = model.score(load(HOLDOUT), frozen["models"])
    save("holdout.json", {"opened_utc": datetime.now(UTC).isoformat(timespec="seconds"), "primary": report})
    show(report, "Held-out weekend, descriptive only")


def secondary():
    models = check_frozen()["models"]
    if not (REPORTS / "holdout.json").exists():
        raise SystemExit("Open the primary holdout result first.")
    days = load(HOLDOUT)
    out = {"fees": [model.score(days, models, fee=f) for f in data.PROTOCOL["orders"]["fee_sensitivities_bp"]],
           "residuals": [model.score(days, models, residual=r) for r in data.PROTOCOL["orders"]["residual_penalties_bp"]],
           "strict_clock": model.score(load(HOLDOUT, strict=True), models), "delay_grid": [], "placebo": None}

    def refit(train_days, options_for):
        build = lambda ds: [load([d], **options_for(d))[0] for d in ds]
        log = []
        fitted = train_both(build(train_days), build(VALIDATION), log)
        result = model.score(build(HOLDOUT), fitted)
        return {"trials": log, "saving_bp": result["primary_saving_bp"],
                "daily_saving_bp": {d: r["mean_cost_bp"]["spot_ridge"] - r["mean_cost_bp"]["spot_swap_ridge"]
                                    for d, r in result["days"].items()}}

    for a in data.FEED_DELAYS:
        for b in data.FEED_DELAYS:
            out["delay_grid"].append({"spot_delay_ms": a, "swap_delay_ms": b,
                                      **refit(TRAIN, lambda d: dict(spot_delay=a, swap_delay=b))})

    # Futures information from the day before. A real effect should vanish.
    everything = TRAIN + VALIDATION + HOLDOUT
    out["placebo"] = refit(TRAIN[1:], lambda d: dict(swap_day=everything[everything.index(d) - 1]))
    save("secondary.json", out)
    print("Placebo saving, bp:", round(out["placebo"]["saving_bp"], 4))


def show(report, title):
    print(title)
    for p, c in report["mean_cost_bp"].items():
        print(f"  {p:16} {c:8.4f} bp   worst 5% mean {report['worst_5pct_mean_bp'][p]:8.4f}")
    print(f"  saving from futures information: {report['primary_saving_bp']:+.4f} bp")
    for d, r in report["days"].items():
        saving = r["mean_cost_bp"]["spot_ridge"] - r["mean_cost_bp"]["spot_swap_ridge"]
        print(f"  {d}: {saving:+.4f} bp, {r['scored']:,} of {r['decisions']:,} decisions scored")


STAGES = {"develop": develop, "freeze": freeze, "holdout": holdout, "secondary": secondary}

if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "prepare" and args[1] in ("dev", "holdout"):
        prepare(args[1])
    elif len(args) == 1 and args[0] in STAGES:
        STAGES[args[0]]()
    else:
        raise SystemExit(__doc__)
