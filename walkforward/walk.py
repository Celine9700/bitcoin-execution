"""Rolling comparison of ridge regression, boosted trees and a small neural network.

  python walk.py run        fit and score every fold, write reports/folds/<n>.json
  python walk.py report     combine the folds and measure decision time, write reports/results.json
"""
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
import platform
import sys
import time

THREADS = 4
os.environ.setdefault("OMP_NUM_THREADS", str(THREADS))

import numpy as np
import polars as pl
from sklearn.ensemble import HistGradientBoostingRegressor

import pipeline

PROTOCOL, HERE = pipeline.PROTOCOL, pipeline.HERE
REPORTS = HERE / "reports"
MODELS, SPLIT = PROTOCOL["models"], PROTOCOL["folds"]
SIMPLE = ["immediate", "delayed", "equal_split"]
FEE = 1.0


def folds(days):
    """Train, validation and test days for each fold. Test weeks never overlap and end on the last day."""
    a, b, c, step, count = (SPLIT[k] for k in ("train_days", "validation_days", "test_days", "step_days", "count"))
    first = len(days) - c - (count - 1) * step
    if first < a + b:
        raise ValueError("Not enough days")
    starts = [first + i * step for i in range(count)]
    return [{"train": days[s - b - a:s - b], "validation": days[s - b:s], "test": days[s:s + c]} for s in starts]


class Day:
    """One day's decisions at one feed delay. Arrays have buys in row 0 and sells in row 1."""

    def __init__(self, day, delay=pipeline.DELAY, cache=pipeline.CACHE):
        frame = pl.scan_parquet(cache / "inputs" / f"{day}.parquet").filter(pl.col("delay") == delay).collect()
        self.day, self.names, n = day, pipeline.features(frame), len(frame) // 2
        if (frame["side"][:n] != 1).any() or not np.array_equal(frame["t"][:n], frame["t"][n:]):
            raise ValueError("Sides are out of order")
        self.t = frame["t"][:n].to_numpy()
        self.x = frame.select(self.names).to_numpy().astype(np.float32)
        two = lambda name: frame[name].to_numpy().reshape(2, n)
        self.fallback, self.scorable = two("fallback")[0], two("scorable")[0]
        self.cost = {k: two(f"cost_{k}").astype(float) for k in ("now", "later", "split")}
        self.filled = {k: two(f"filled_{k}").astype(float) for k in ("now", "later", "split")}
        full = np.logical_and.reduce([f == 1 for f in self.filled.values()]).all(axis=0)
        self.scored = full & self.scorable  # the same orders for every policy
        self.usable = self.scored & ~self.fallback


def training(days):
    keep = [np.tile(d.usable, 2) for d in days]
    x = np.concatenate([d.x[k] for d, k in zip(days, keep)])
    y = np.concatenate([(d.cost["later"] - d.cost["now"]).ravel()[k] for d, k in zip(days, keep)])
    return x, y


class Ridge:
    def __init__(self, x, y, setting):
        x = x.astype(float)
        self.centre, self.scale, self.level = x.mean(axis=0), x.std(axis=0), y.mean()
        self.scale[self.scale <= 1e-9 * np.maximum(1, np.abs(self.centre))] = np.inf
        z = (x - self.centre) / self.scale
        self.slopes = np.linalg.solve(z.T @ z / len(y) + setting * np.eye(x.shape[1]), z.T @ (y - self.level) / len(y))

    def predict(self, x):
        return self.level + ((x - self.centre) / self.scale) @ self.slopes


class Trees:
    def __init__(self, x, y, setting):
        s = MODELS["boosted_trees"]
        self.fitted = HistGradientBoostingRegressor(
            max_iter=s["iterations"], learning_rate=s["learning_rate"], max_leaf_nodes=setting,
            min_samples_leaf=s["min_rows_per_leaf"], early_stopping=False, random_state=0).fit(x, y)

    def predict(self, x):
        return self.fitted.predict(x)


class Network:
    def __init__(self, x, y, setting):
        import torch
        torch.set_num_threads(THREADS)
        torch.manual_seed(PROTOCOL["seed"])
        s, self.torch = MODELS["neural_network"], torch
        self.centre, scale = x.mean(axis=0, dtype=float), x.std(axis=0, dtype=float)
        self.scale = np.where(scale <= 1e-9 * np.maximum(1, np.abs(self.centre)), np.inf, scale)
        self.level, self.spread = y.mean(), y.std()
        layers, width = [], x.shape[1]
        for _ in range(s["hidden_layers"]):
            layers += [torch.nn.Linear(width, setting), torch.nn.ReLU()]
            width = setting
        self.net = torch.nn.Sequential(*layers, torch.nn.Linear(width, 1))
        z, target = self.scaled(x), torch.from_numpy(((y - self.level) / self.spread).astype(np.float32))
        optimiser = torch.optim.AdamW(self.net.parameters(), lr=s["learning_rate"], weight_decay=s["weight_decay"])
        for _ in range(s["epochs"]):
            for rows in torch.randperm(len(z)).split(s["batch"]):
                optimiser.zero_grad()
                ((self.net(z[rows])[:, 0] - target[rows]) ** 2).mean().backward()
                optimiser.step()
        self.net.eval()

    def scaled(self, x):  # clipped, so that one extreme input cannot dominate
        return self.torch.from_numpy(np.clip((x - self.centre) / self.scale, -10, 10).astype(np.float32))

    def predict(self, x):
        with self.torch.inference_mode():
            return self.net(self.scaled(x))[:, 0].numpy().astype(float) * self.spread + self.level


FAMILIES = {"ridge": (Ridge, MODELS["ridge"]["penalty"]), "boosted_trees": (Trees, MODELS["boosted_trees"]["leaves"]),
            "neural_network": (Network, MODELS["neural_network"]["width"])}


def costs(day, policy, waits=None):
    """Cost in basis points, fee included, of the scored orders under one policy."""
    if policy == "equal_split":
        chosen = np.where(day.fallback, day.cost["now"], day.cost["split"])
    else:
        if policy != "model":
            waits = np.full(day.cost["now"].shape, policy == "delayed")
        chosen = np.where(waits & ~day.fallback, day.cost["later"], day.cost["now"])
    return chosen[:, day.scored] + FEE


def decide(model, x):
    return model.predict(x).reshape(2, -1) < 0


def tail(values, share=0.05):
    ordered = np.sort(np.concatenate(values))
    return float(ordered[-max(1, int(len(ordered) * share)):].mean())


def run_fold(job):
    number, fold = job
    started = time.time()
    x, y = training([Day(d) for d in fold["train"]])
    validation, test = ([Day(d) for d in fold[k]] for k in ("validation", "test"))
    trials, chosen = [], {}
    for name, (build, settings) in FAMILIES.items():
        best = None
        for setting in settings:
            model = build(x, y, setting)
            cost = float(np.mean([costs(d, "model", decide(model, d.x)).mean() for d in validation]))
            trials.append({"model": name, "setting": setting, "validation_cost_bp": cost})
            if best is None or cost < best[0]:
                best = cost, setting, model
        chosen[name] = best[1:]
    rows = {p: [costs(d, p) for d in test] for p in SIMPLE}
    share = {}
    for name, (_, model) in chosen.items():
        waits = [decide(model, d.x) for d in test]
        rows[name] = [costs(d, "model", w) for d, w in zip(test, waits)]
        share[name] = float(np.mean([(w & ~d.fallback)[:, d.scored].mean() for d, w in zip(test, waits)]))
    late = {}
    for age in PROTOCOL["secondary"]["added_age_ms"]:
        old = [Day(d, pipeline.DELAY + age) for d in fold["test"]]
        late[age] = {name: [late_cost(now, then, model) for now, then in zip(test, old)] for name, (_, model) in chosen.items()}
    out = {"fold": number, **fold, "training_orders": len(y), "trials": trials,
           "settings": {k: v[0] for k, v in chosen.items()}, "share_waiting": share, "scored_orders": int(sum(r.size for r in rows["ridge"])),
           "daily_cost_bp": {p: [float(r.mean()) for r in v] for p, v in rows.items()},
           "daily_worst_5pct_bp": {p: [tail([r.ravel()]) for r in v] for p, v in rows.items()},
           "worst_5pct_bp": {p: tail([r.ravel() for r in v]) for p, v in rows.items()},
           "worst_1pct_bp": {p: tail([r.ravel() for r in v], 0.01) for p, v in rows.items()},
           "daily_cost_with_added_age_bp": late}
    (REPORTS / "folds").mkdir(parents=True, exist_ok=True)
    (REPORTS / "folds" / f"{number}.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"fold {number}: {fold['test'][0]} to {fold['test'][-1]}, {out['settings']}, "
          + ", ".join(f"{p} {np.mean(v):.4f}" for p, v in out["daily_cost_bp"].items()) + f", {time.time() - started:.0f} s", flush=True)


def late_cost(now, then, model):
    """Decide from older data, pay today's prices. Times without older data trade at once."""
    place = np.searchsorted(then.t, now.t)
    found = (place < len(then.t)) & (then.t[np.minimum(place, len(then.t) - 1)] == now.t)
    waits = np.zeros((2, len(now.t)), bool)
    waits[:, found] = (decide(model, then.x) & ~then.fallback)[:, place[found]]
    return float(costs(now, "model", waits).mean())


def bootstrap():
    """Release 2's estimator, imported and not copied."""
    sys.path.insert(0, str(pipeline.EXECUTION / "release2"))
    import release2
    return release2.estimate, release2.holm


def decision_time():
    """Time for one decision (a buy and a sell) on one thread, inputs already computed."""
    import torch
    from threadpoolctl import threadpool_limits
    fold = folds(list(pipeline.sources()))[-1]
    x, y = training([Day(d) for d in fold["train"][-3:]])  # a model of the same size, not the scored one
    sample = Day(fold["test"][-1]).x
    n, out = len(sample) // 2, {}
    settings = json.loads((REPORTS / "folds" / f"{SPLIT['count']}.json").read_text(encoding="utf-8"))["settings"]
    for name, (build, _) in FAMILIES.items():
        model = build(x, y, settings[name])
        torch.set_num_threads(1)
        times = []
        with threadpool_limits(1):
            for i in range(3500):
                pair = sample[[i, i + n]]
                begin = time.perf_counter_ns()
                model.predict(pair)
                times.append(time.perf_counter_ns() - begin)
        used = np.array(times[500:]) / 1000  # the first calls warm caches
        out[name] = {"p50_us": float(np.quantile(used, .5)), "p99_us": float(np.quantile(used, .99))}
    return {"machine": platform.processor(), "python": platform.python_version(), "calls": 3000, "models": out}


def report():
    estimate, holm = bootstrap()
    parts = [json.loads((REPORTS / "folds" / f"{i + 1}.json").read_text(encoding="utf-8")) for i in range(SPLIT["count"])]
    days = [d for p in parts for d in p["test"]]
    daily = {p: np.concatenate([x["daily_cost_bp"][p] for x in parts]) for p in parts[0]["daily_cost_bp"]}
    # The worst 5% is measured inside each day, then averaged, so that a wild week cannot fill the whole tail.
    risk = {p: float(np.mean(np.concatenate([x["daily_worst_5pct_bp"][p] for x in parts]))) for p in daily}
    pair = lambda worse, better: estimate(daily[worse] - daily[better])
    primary = {m: pair("ridge", m) for m in ("boosted_trees", "neural_network")}
    for e, p in zip(primary.values(), holm([e["p"] for e in primary.values()])):
        e["p_holm"] = p
    extra = {}
    for age in map(str, PROTOCOL["secondary"]["added_age_ms"]):
        extra[age] = {m: {"mean_cost_bp": float(np.mean(np.concatenate([x["daily_cost_with_added_age_bp"][age][m] for x in parts]))),
                          "saving_over_immediate_bp": estimate(daily["immediate"] - np.concatenate([x["daily_cost_with_added_age_bp"][age][m] for x in parts]))}
                      for m in FAMILIES}
    out = {"status": PROTOCOL["status"], "test_days": len(days), "first": days[0], "last": days[-1],
           "scored_orders": sum(x["scored_orders"] for x in parts),
           "mean_cost_bp": {p: float(v.mean()) for p, v in daily.items()}, "mean_daily_worst_5pct_bp": risk,
           "worst_day_bp": {p: float(v.max()) for p, v in daily.items()},
           "share_waiting": {m: float(np.mean([x["share_waiting"][m] for x in parts])) for m in FAMILIES},
           "saving_over_ridge": primary, "saving_over_immediate": {m: pair("immediate", m) for m in FAMILIES},
           "added_age_ms": extra, "settings_by_fold": [x["settings"] for x in parts],
           "protocol_sha256": hashlib.sha256((HERE / "protocol.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
           "decision_time": decision_time()}
    (REPORTS / "results.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k not in ("settings_by_fold",)}, indent=1))


def run():
    jobs = list(enumerate(folds(list(pipeline.sources())), 1))
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(run_fold, jobs))


if __name__ == "__main__":
    if sys.argv[1:] in (["run"], ["report"]):
        globals()[sys.argv[1]]()
    else:
        raise SystemExit(__doc__)
