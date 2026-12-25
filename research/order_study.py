"""Run from the repository root with python -m research.order_study [--phase]."""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import platform
import sys

import numpy as np
import scipy
from threadpoolctl import threadpool_limits

from .tail_policy import Panel, evaluate, solve

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DESIGN = HERE / "order_design.json"
DEV = tuple(f"2026-10-{n:02d}" for n in range(5, 10))
FRACTION = np.array([0.0, 0.5, 1.0])


@contextmanager
def original_study():
    """Isolate the original flat imports from those of the liquidity study."""
    names = ("data", "model", "study")
    saved = {k: sys.modules.pop(k) for k in names if k in sys.modules}
    sys.path.insert(0, str(ROOT / "execution"))
    try:
        import study
        yield study
    finally:
        sys.path.pop(0)
        for k in names:
            sys.modules.pop(k, None)
        sys.modules.update(saved)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_dates(cfg):
    if tuple(cfg["fit"] + cfg["calibrate"] + cfg["inspect"]) != DEV or any(
            not cfg[k] for k in ("fit", "calibrate", "inspect")):
        raise ValueError("Only the five ordered development days are allowed")


def check_grid(signals, fills, day_end, stride):
    """Reject silent sample truncation before Day intersects the replay tables."""
    for table in signals:
        if np.any(np.diff(table["t"]) != stride):
            raise ValueError("Nonconsecutive decision grid")
    warm = [s["t"][s["warm"] == 1] for s in signals]
    expected = np.intersect1d(*warm)
    expected = expected[expected + max(fills) < day_end]
    for wait, x in fills.items():
        if not np.isin(expected, x["t"]).all():
            raise ValueError(f"Missing arrival record at wait {wait} ms")
    return expected


def load(study, date, scenario, inputs, phase=None):
    if date not in DEV or (phase is not None and date != DEV[-1]):
        raise ValueError("Outside the exploratory sample")
    data = study.data
    previous = data.SAMPLES
    if phase is not None:
        data.SAMPLES = ROOT / ".tmp-research" / "phase" / str(phase)
    try:
        pairs = []
        strict = scenario["strict"]
        for market, delay in (("SPOT", scenario["spot_ms"]), ("SWAP", scenario["swap_ms"])):
            path = data.sample_path(date, market, strict)
            name = str(path.relative_to(ROOT).as_posix())
            if name not in inputs:
                inputs[name] = digest(path)
            signals, fills = data.load(date, market, strict)
            s = signals[delay]
            if np.any(s["source_ts"] > s["t"] - delay - int(strict)) or np.any(np.diff(s["t"]) <= 0):
                raise ValueError(f"Signal clock or key violation in {path.name}")
            if market == "SPOT":
                for wait in data.WAITS:
                    x = fills[wait]
                    if np.any(x["source_ts"] > x["t"] + wait - int(strict)) or np.any(np.diff(x["t"]) <= 0):
                        raise ValueError(f"Arrival clock or key violation in {path.name}")
            pairs.append((signals, fills))
        midnight = np.datetime64(date, "ms").astype(np.int64)
        expected = check_grid([pairs[0][0][scenario["spot_ms"]], pairs[1][0][scenario["swap_ms"]]],
                              pairs[0][1], midnight + 86_400_000, data.T["decision_stride"])
        day = study.model.Day(*pairs, date, spot_delay=scenario["spot_ms"], swap_delay=scenario["swap_ms"])
        if not np.array_equal(day.t, expected):
            raise ValueError("Common decision grid mismatch")
        if (not day.scorable.any() or day.t.min() < midnight
                or day.t.max() + max(data.WAITS) >= midnight + 86_400_000):
            raise ValueError("No scorable rows or the label crosses midnight")
        return day
    finally:
        data.SAMPLES = previous


def features(day, fitted):
    x = day.x[fitted["policy"]]
    design = np.stack([x[k] for k in fitted["features"]], axis=-1)
    score = fitted["intercept"] + ((design - fitted["centre"]) / fitted["scale"]) @ fitted["slopes"]
    return score, x["volatility_60s"]


def partition(train, fitted, cfg):
    def values(i):
        return np.concatenate([features(d, fitted)[i][:, d.usable].ravel() for d in train])
    return np.quantile(values(0), cfg["score_quantiles"]), np.quantile(values(1), cfg["volatility_quantile"])


def classify(score, vol, edges, high):
    if not np.isfinite(score).all() or not np.isfinite(vol).all():
        raise ValueError("Non-finite state")
    return 2 * np.searchsorted(edges, score, side="right") + (vol > high).astype(int)


def align_phases(days):
    """Pair origins across phases. A later cutoff can admit an extra warmup row."""
    keys = [d.t[d.scorable] - offset for offset, d in days.items()]
    common = keys[0]
    for key in keys[1:]:
        common = np.intersect1d(common, key)
    if not len(common):
        raise ValueError("No common phase origins")
    for offset, d in days.items():
        d.scorable = d.scorable & np.isin(d.t - offset, common)
    return {"common_origins": len(common),
            "excluded": {p: len(k) - len(common) for p, k in zip(days, keys)}}


def prepare(model, day, fitted, bins, cfg):
    score, vol = features(day, fitted)
    cells = classify(score, vol, *bins)
    keep = lambda a: a[:, day.scorable].ravel()
    forced = np.tile(day.fallback[day.scorable], 2)
    costs, incomplete = [], []
    for action in cfg["actions"]:
        cost, filled = model.outcome(day, action)
        if np.any((filled < 0) | (filled > 1)):
            raise ValueError("Invalid fill fraction")
        costs.append(keep(filled * (cost + model.FEE) + (1 - filled) * cfg["unfilled_cost_bp"]))
        incomplete.append(int((keep(filled) < 1).sum()))
    base = np.column_stack(costs)
    stress = base + np.outer(~forced, FRACTION * cfg["delayed_surcharge_bp"])
    info = {"origins": len(day.t), "scored_parents": len(base), "forced_parents": int(forced.sum()),
            "unscored_parents": int(2 * (~day.scorable).sum()), "partial_or_missing": incomplete,
            "stale_arrival_parents": int(2 * ((day.arrival_age > model.MAX_AGE) & day.scorable).sum())}
    return Panel(stress, keep(cells), forced), base, keep(score), info


def inspect(model, day, fitted, bins, policies, cfg):
    stress, base, score, coverage = prepare(model, day, fitted, bins, cfg)
    nominal = Panel(base, stress.cells, stress.forced)
    mass = cfg["tail_mass"]

    def summarize(weights):
        out = evaluate(stress, weights, mass)
        plain = evaluate(nominal, weights, mass)
        delayed = float(np.dot(out["action_share"], FRACTION))
        out.update(nominal_saving_bp=plain["saving_bp"], nominal_extra_es_bp=plain["extra_es_bp"],
                   break_even_surcharge_bp=plain["saving_bp"] / delayed if delayed > 1e-12 else None)
        return out

    def fixed(action):
        return summarize(np.eye(3)[np.where(stress.forced, 0, action)])

    metrics = {name: fixed(i) for i, name in enumerate(cfg["actions"])}
    metrics["raw_ridge"] = fixed(np.where(score < 0, 2, 0))
    metrics["hindsight_only"] = fixed(stress.costs.argmin(axis=1))
    for budget, policy in policies.items():
        m = summarize(stress.weights(policy))
        m["within_budget"] = bool(m["extra_es_bp"] <= budget + 1e-8)
        metrics[f"budget_{budget}"] = m
    return {"coverage": coverage, "policies": metrics}


def main(phase=False):
    cfg = json.loads(DESIGN.read_text(encoding="utf-8"))
    check_dates(cfg)
    inputs, output = {}, {}
    with original_study() as study, threadpool_limits(limits=1):
        lock = study.check_frozen()
        if tuple(study.TRAIN + study.VALIDATION) != DEV:
            raise ValueError("Development dates changed")
        if cfg["actions"] != ["immediate", "equal_split", "delayed"]:
            raise ValueError("Unexpected action order")
        scenarios = cfg["scenarios"]
        train = [load(study, d, scenarios[0], inputs) for d in cfg["fit"]]
        models = {name: study.model.fit(train, name, cfg["ridge_penalty"]) for name in cfg["scores"]}
        cal = [(d, i, load(study, d, s, inputs)) for d in cfg["calibrate"] for i, s in enumerate(scenarios)]
        plans = {}
        for name, fitted in models.items():
            bins = partition(train, fitted, cfg)
            panels = [prepare(study.model, day, fitted, bins, cfg)[0] for _, _, day in cal]
            policies, summary = {}, {}
            for budget in cfg["extra_es_budgets_bp"]:
                weights, info = solve(panels, 2 * (len(bins[0]) + 1), cfg["tail_mass"], budget,
                                      cfg["min_parents_per_cell"])
                policies[budget] = weights
                summary[budget] = {**info, "probabilities": weights.tolist()}
            plans[name] = bins, policies
            output[name] = {"ridge": fitted, "score_edges": bins[0].tolist(), "high_vol": float(bins[1]),
                            "calibration": summary, "inspection": {}}

        # No inspection-day values are loaded until all policies have been fixed.
        matching = {}
        for date in cfg["inspect"]:
            jobs = {f"scenario_{i}": load(study, date, s, inputs) for i, s in enumerate(scenarios)}
            if phase:
                shifted = {p: load(study, date, scenarios[0], inputs, p) for p in (0, 250, 500, 750)}
                matching[date] = align_phases(shifted)
                jobs.update({f"phase_{p}": d for p, d in shifted.items()})
            for key, day in jobs.items():
                for name, fitted in models.items():
                    result = inspect(study.model, day, fitted, *plans[name], cfg)
                    output[name]["inspection"][date + "/" + key] = result
                    focus = result["policies"][f"budget_{cfg['focus_budget_bp']}"]
                    print(f"{name:16} {key:12} gain {focus['saving_bp']:+.6f} bp, "
                          f"extra ES {focus['extra_es_bp']:+.6f} bp, passes {focus['within_budget']}")
        if phase:
            for result in output.values():
                for date in cfg["inspect"]:
                    if result["inspection"][date + "/phase_0"] != result["inspection"][date + "/scenario_0"]:
                        raise ArithmeticError("Zero-phase replay did not match the original")
        if any(digest(ROOT / p) != expected for p, expected in inputs.items()) or study.check_frozen() != lock:
            raise RuntimeError("Study inputs changed during replay")
        sources = [DESIGN, HERE / "order_study.py", HERE / "tail_policy.py"]
        if phase:
            sources.extend(sorted(HERE.glob("phase*.*")))
        report = {"design": cfg, "input_sha256": inputs, "code_sha256": {p.name: digest(p) for p in sources},
                  "phase_matching": matching,
                  "calibration_order": [f"{d}/scenario_{i}" for d, i, _ in cal],
                  "frozen_execution_sha256": lock["files"], "results": output,
                  "versions": {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__}}
    path = HERE / "results" / "orders.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", action="store_true", help="Also use the alternative clocks from research.phase_replay")
    main(parser.parse_args().phase)
