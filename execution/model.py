"""Features, ridge regression, waiting policies and paired execution cost.

Costs are in basis points of the spot midpoint seen at the decision. Lower is
better. Arrays named by side have shape (2, n): row 0 buys, row 1 sells.
"""
import numpy as np

import data

FEE = data.PROTOCOL["orders"]["one_way_fee_bp_of_decision_notional"]
MAX_AGE = data.T["maximum_source_age_at_cutoff"]
LAMBDAS = data.PROTOCOL["model"]["lambda_grid"]
SIDES = np.array([[1.0], [-1.0]])
SIMPLE = ["immediate", "delayed", "equal_split"]


def pick(table, t):
    """Rows of a sampled table at decision times t, all of which must exist."""
    i = np.searchsorted(table["t"], t)
    if not np.array_equal(table["t"][i], t):
        raise ValueError("Missing decision time")
    return {k: v[i] for k, v in table.items()}


def fill_cost(x, half, mid2):
    """Cost of the filled part, and filled fraction, for a full or half order."""
    want = data.ORDER // (2 if half else 1)
    prefix = "half_" if half else ""
    filled = np.stack([x[prefix + "buy_filled"], x[prefix + "sell_filled"]]).astype(float)
    notional = np.stack([x[prefix + "buy_notional"], x[prefix + "sell_notional"]]).astype(float)
    mid = mid2 / 2
    with np.errstate(divide="ignore", invalid="ignore"):
        cost = np.where(filled > 0, SIDES * (notional / filled - mid) / mid * 1e4, 0.0)
    return cost, filled / want


def signal_columns(s, cut):
    """Side-aware features from one book. Positive directional values push the price up."""
    mid = s["mid2"].astype(float)
    change = lambda past: 1e4 * (mid - s[past]) / s[past]
    skew = lambda b, a: (s[b] - s[a]) / (s[b] + s[a])
    return {
        "signed": {"skew_top": skew("bid_qty", "ask_qty"), "skew_5": skew("bid_depth", "ask_depth"),
                   "return_100ms": change("mid2_100ms"), "return_1s": change("mid2_1s")},
        "age_s": (cut - s["source_ts"]) / 1000,
    }


class Day:
    """Everything known and everything that happened at each decision of one UTC day.

    `swap_day` replaces the futures information with another day's, for the placebo.
    """

    def __init__(self, spot, swap, day, spot_delay=data.T["spot_feed_delay"],
                 swap_delay=data.T["swap_feed_delay"], swap_day=None, spot_at_swap=None):
        self.day = day
        spot_signals, fills = spot
        s, w = spot_signals[spot_delay], swap[0][swap_delay]
        shift = 0
        pair = s
        if swap_day:  # match the same clock time on the other day, with that day's own spot
            shift = int((np.datetime64(day) - np.datetime64(swap_day)) / np.timedelta64(1, "ms"))
            pair = spot_at_swap[0][spot_delay]
        t = s["t"][(s["warm"] == 1)]
        for table, offset in ((w, shift), (pair, shift)):
            t = t[np.isin(t, table["t"][table["warm"] == 1] + offset)]
        for wait in data.WAITS:
            t = t[np.isin(t, fills[wait]["t"])]
        self.t = t
        s, w, pair = pick(s, t), pick(w, t - shift), pick(pair, t - shift)
        now, later = (pick(fills[k], t) for k in data.WAITS)

        # Stale or broken input means every policy trades at once, as the protocol says.
        age = lambda q, d, off: t - off - d - q["source_ts"]
        self.fallback = ((s["valid"] == 0) | (w["valid"] == 0) | (age(s, spot_delay, 0) > MAX_AGE)
                         | (age(w, swap_delay, shift) > MAX_AGE))
        # A row without a valid spot book has no benchmark price, so it cannot be scored.
        self.scorable = s["valid"] == 1
        mid2 = np.where(self.scorable, s["mid2"], 1).astype(float)
        self.cost, self.filled = {}, {}
        for name, x, half in (("now", now, False), ("later", later, False),
                              ("now_half", now, True), ("later_half", later, True)):
            self.cost[name], self.filled[name] = fill_cost(x, half, mid2)
        self.arrival_age = np.maximum(t + data.WAITS[0] - now["source_ts"], t + data.WAITS[1] - later["source_ts"])

        safe = lambda q: {k: np.where(q["valid"] == 1, v, 1) if k not in ("t", "source_ts") else v for k, v in q.items()}
        s, w, pair = safe(s), safe(w), safe(pair)
        sp, sw = signal_columns(s, t - spot_delay), signal_columns(w, t - shift - swap_delay)
        both = lambda v: np.broadcast_to(v, (2, len(t)))
        signed = lambda v: SIDES * v
        take, join = np.stack([s["ask_depth"], s["bid_depth"]]), np.stack([s["bid_depth"], s["ask_depth"]])
        spot_x = {"side": signed(np.ones(len(t))), "spread": both(1e4 * (s["ask"] - s["bid"]) / (s["mid2"] / 2)),
                  "volatility_60s": both(s["vol_bp"]), "spot_age": both(sp["age_s"]),
                  "depth_taken": np.log(take), "depth_joined": np.log(join)}
        spot_x |= {f"side_x_spot_{k}": signed(v) for k, v in sp["signed"].items()}
        gap = lambda key: 1e4 * (w[key] - pair[key]) / pair[key]
        swap_x = {f"side_x_swap_{k}": signed(v) for k, v in sw["signed"].items()}
        swap_x |= {"swap_age": both(sw["age_s"]), "side_x_gap": signed(gap("mid2")),
                   "side_x_gap_change": signed(gap("mid2") - gap("mid2_1s"))}
        self.x = {"spot_ridge": spot_x, "spot_swap_ridge": spot_x | swap_x}

    @property
    def target(self):
        return self.cost["later"] - self.cost["now"]

    @property
    def usable(self):
        """Training rows: fresh inputs and both outcomes completely filled, on both sides."""
        full = (self.filled["now"] == 1) & (self.filled["later"] == 1)
        return full.all(axis=0) & ~self.fallback & self.scorable


def matrix(days, name, rows):
    """Stack buys and sells of the chosen decisions into (observations, features)."""
    return np.concatenate([np.stack([v[:, r].ravel() for v in d.x[name].values()], axis=1) for d, r in zip(days, rows)])


def fit(days, name, penalty):
    """Minimise mean squared error + penalty * sum of squared slopes, with a free intercept."""
    rows = [d.usable for d in days]
    x = matrix(days, name, rows)
    y = np.concatenate([d.target[:, r].ravel() for d, r in zip(days, rows)])
    centre, scale = x.mean(axis=0), x.std(axis=0)
    keep = scale > 1e-12 * np.maximum(1, np.abs(centre))
    z = (x[:, keep] - centre[keep]) / scale[keep]
    slopes = np.linalg.solve(z.T @ z / len(y) + penalty * np.eye(keep.sum()), z.T @ (y - y.mean()) / len(y))
    names = [n for n, k in zip(days[0].x[name], keep) if k]
    return {"policy": name, "penalty": penalty, "rows": len(y), "features": names, "centre": centre[keep].tolist(),
            "scale": scale[keep].tolist(), "slopes": slopes.tolist(), "intercept": float(y.mean())}


def waits(day, model):
    """True where the model predicts that waiting is strictly cheaper."""
    x = np.stack([day.x[model["policy"]][n] for n in model["features"]], axis=-1)
    predicted = model["intercept"] + (x - np.array(model["centre"])) / np.array(model["scale"]) @ np.array(model["slopes"])
    return (predicted < 0) & ~day.fallback


def outcome(day, policy, model=None):
    """(cost of what filled before fees, filled fraction) for each side and decision."""
    now, later = ((day.cost[k], day.filled[k]) for k in ("now", "later"))
    if policy == "equal_split":
        (c0, f0), (c1, f1) = ((day.cost[k], day.filled[k]) for k in ("now_half", "later_half"))
        filled = (f0 + f1) / 2
        with np.errstate(invalid="ignore"):
            split = np.where(filled > 0, (c0 * f0 + c1 * f1) / (2 * np.where(filled > 0, filled, 1)), 0.0)
        return np.where(day.fallback, now[0], split), np.where(day.fallback, now[1], filled)
    wait = {"immediate": lambda: np.zeros_like(now[0], bool), "delayed": lambda: np.broadcast_to(~day.fallback, now[0].shape)}
    chosen = wait[policy]() if policy in wait else waits(day, model)
    return np.where(chosen, later[0], now[0]), np.where(chosen, later[1], now[1])


def score(days, models, fee=FEE, residual=None):
    """Score every policy on the same decisions.

    residual=None keeps only decisions that every policy fills completely.
    Otherwise all scorable decisions count and missing size costs `residual` bp.
    """
    policies = SIMPLE + [m["policy"] for m in models]
    by_name = {m["policy"]: m for m in models}
    report = {"fee_bp": fee, "residual_penalty_bp": residual, "days": {}}
    pooled = {p: [] for p in policies}
    for d in days:
        results = {p: outcome(d, p, by_name.get(p)) for p in policies}
        mask = d.scorable.copy()
        incomplete = {p: int((f[:, d.scorable] < 1).sum()) for p, (_, f) in results.items()}
        if residual is None:
            for _, f in results.values():
                mask &= (f == 1).all(axis=0)
        if not mask.any():
            raise ValueError(f"No complete decisions on {d.day}")
        costs = {p: (f * (c + fee) + (1 - f) * (residual or 0))[:, mask] for p, (c, f) in results.items()}
        for p, c in costs.items():
            pooled[p].append(c.ravel())
        report["days"][d.day] = {
            "decisions": len(d.t), "scored": int(mask.sum()), "fallback": int(d.fallback.sum()),
            "stale_at_arrival": int((d.arrival_age > MAX_AGE).sum()),
            "mean_cost_bp": {p: float(c.mean()) for p, c in costs.items()}, "incomplete_orders": incomplete,
            "share_waiting": {p: float(waits(d, m)[:, mask].mean()) for p, m in by_name.items()}}
        if set(by_name) >= {"spot_ridge", "spot_swap_ridge"}:
            a, b = (waits(d, by_name[p])[:, mask] for p in ("spot_ridge", "spot_swap_ridge"))
            report["days"][d.day]["share_changed_by_swap"] = float((a != b).mean())
    average = {p: float(np.mean([r["mean_cost_bp"][p] for r in report["days"].values()])) for p in policies}
    report["mean_cost_bp"] = average  # days weigh equally
    report["p95_cost_bp"] = {p: float(np.quantile(np.concatenate(c), 0.95)) for p, c in pooled.items()}
    tail = lambda c: float(np.sort(c)[-max(1, len(c) // 20):].mean())
    report["worst_5pct_mean_bp"] = {p: tail(np.concatenate(c)) for p, c in pooled.items()}
    if set(by_name) >= {"spot_ridge", "spot_swap_ridge"}:
        report["primary_saving_bp"] = average["spot_ridge"] - average["spot_swap_ridge"]
    return report


def select(train, validation, name, log):
    """Fit each penalty on training days, keep the cheapest on validation. Larger penalty wins ties."""
    best = None
    for penalty in sorted(LAMBDAS, reverse=True):
        model = fit(train, name, penalty)
        cost = score(validation, [model])["mean_cost_bp"][name]
        log.append({"policy": name, "penalty": penalty, "validation_cost_bp": cost})
        if best is None or cost < best[0]:
            best = cost, model
    return best[1]
