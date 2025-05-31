import io
import json

import numpy as np
import pytest

from conftest import market
import audit
import data
import model
import study

DAYS = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08"]


def load(days, **options):
    return study.load(days, **options)


def fitted(days):
    return study.train_both(days[:2], days[2:3], [])


def test_worked_example_from_the_plan():
    # Bid 99.99, ask 100.01. Buying at 100.01 costs 1 bp. Waiting and paying 100.04 costs 4 bp.
    order = data.ORDER
    row = lambda buy, sell: {k: np.array([v]) for k, v in dict(
        buy_filled=order, buy_notional=order * buy, sell_filled=order, sell_notional=order * sell).items()}
    mid2 = np.array([2000.0])
    now, _ = model.fill_cost(row(1000.1, 999.9), False, mid2)
    later, filled = model.fill_cost(row(1000.4, 999.6), False, mid2)
    assert np.allclose(now, 1) and np.allclose(later, 4) and (filled == 1).all()


def test_partial_fill_is_visible():
    x = {k: np.array([v]) for k, v in dict(buy_filled=data.ORDER // 4, buy_notional=data.ORDER // 4 * 1001,
                                           sell_filled=0, sell_notional=0).items()}
    cost, filled = model.fill_cost(x, False, np.array([2000.0]))
    assert filled[:, 0].tolist() == [0.25, 0] and np.isclose(cost[0, 0], 10) and cost[1, 0] == 0


def test_finds_a_real_lead(synthetic):
    synthetic(DAYS, lag_steps=5)
    days = load(DAYS)
    report = model.score(days[3:], fitted(days))
    assert report["primary_saving_bp"] > 0.1
    assert report["mean_cost_bp"]["spot_swap_ridge"] < min(report["mean_cost_bp"][p] for p in model.SIMPLE)


def test_finds_nothing_when_there_is_nothing(synthetic):
    synthetic(DAYS, lag_steps=None)
    days = load(DAYS)
    lead = abs(model.score(days[3:], fitted(days))["primary_saving_bp"])
    assert lead < 0.05


def test_placebo_removes_the_lead(synthetic):
    synthetic(DAYS, lag_steps=5)
    days = [load([d], swap_day=p)[0] for p, d in zip(DAYS, DAYS[1:])]
    assert len(days[0].t) > 200
    models = study.train_both(days[:1], days[1:2], [])
    assert abs(model.score(days[2:], models)["primary_saving_bp"]) < 0.05


def test_the_future_cannot_change_a_decision():
    lines = market(DAYS[0], 5, 1)
    cut = 9000
    changed = {k: v[:cut] + market(DAYS[0], None, 99)[k][cut:] for k, v in lines.items()}
    runs = []
    for version in (lines, changed):
        tables = {k: data.run_engine(io.BytesIO(b"".join(v)), data.INSTRUMENTS[k],
                                     order=data.ORDER if k == "SPOT" else 0) for k, v in version.items()}
        split = lambda table, key: {int(d): {k: x[table[key] == d] for k, x in table.items()} for d in np.unique(table[key])}
        runs.append(model.Day(*[(split(tables[m][0], "delay"), split(tables[m][1], "wait")) for m in ("SPOT", "SWAP")], DAYS[0]))
    boundary = json.loads(lines["SPOT"][cut])["ts"]
    before = runs[0].t < int(boundary)
    assert before.sum() > 100 and (~before).sum() > 50
    for name in study.POLICIES:
        for feature, values in runs[0].x[name].items():
            assert np.array_equal(values[:, before], runs[1].x[name][feature][:, before]), feature
    assert not np.array_equal(runs[0].x["spot_ridge"]["side_x_spot_return_1s"], runs[1].x["spot_ridge"]["side_x_spot_return_1s"])


def test_equal_fees_cancel_and_sides_mirror(synthetic):
    synthetic(DAYS, lag_steps=5)
    days = load(DAYS)
    models = fitted(days)
    free, charged = (model.score(days[3:], models, fee=f) for f in (0, 5))
    assert np.isclose(free["primary_saving_bp"], charged["primary_saving_bp"], atol=1e-12)
    assert np.isclose(charged["mean_cost_bp"]["delayed"] - free["mean_cost_bp"]["delayed"], 5)
    x = days[0].x["spot_swap_ridge"]
    for name, v in x.items():
        if name.startswith("side"):
            assert np.array_equal(v[0], -v[1]), name


def test_ridge_solves_the_stated_objective(synthetic):
    synthetic(DAYS[:1], lag_steps=5)
    days = load(DAYS[:1])
    m = model.fit(days, "spot_ridge", 0.01)
    rows = [d.usable for d in days]
    names = list(days[0].x["spot_ridge"])
    x = model.matrix(days, "spot_ridge", rows)[:, [names.index(f) for f in m["features"]]]
    y = np.concatenate([d.target[:, r].ravel() for d, r in zip(days, rows)])
    z = (x - m["centre"]) / m["scale"]
    loss = lambda b, c: np.mean((y - c - z @ b) ** 2) + 0.01 * np.sum(b**2)
    best = loss(np.array(m["slopes"]), m["intercept"])
    rng = np.random.default_rng(0)
    assert all(loss(np.array(m["slopes"]) + rng.normal(0, 1e-3, len(m["slopes"])), m["intercept"]) > best for _ in range(50))
    assert loss(np.array(m["slopes"]), m["intercept"] + 1e-3) > best


def test_stale_feed_forces_immediate_execution(synthetic):
    synthetic(DAYS, lag_steps=5)
    days = load(DAYS)
    models = fitted(days)
    path = data.sample_path(DAYS[3], "SWAP")
    with np.load(path) as z:
        table = {k: z[k] for k in z.files}
    table["S_source_ts"] = table["S_source_ts"] - 5000
    np.savez_compressed(path, **table)
    stale = load(DAYS[3:])
    assert stale[0].fallback.all()
    costs = model.score(stale, models)["mean_cost_bp"]
    assert len(set(costs.values())) == 1


def test_audit_catches_planted_defects(synthetic):
    synthetic(DAYS[:1], lag_steps=5)
    db = audit.database(DAYS[:1])
    assert not any(audit.violations(db).values())
    defects = {
        "signal uses data from after its cutoff": "UPDATE signal SET source_ts = t - delay + 1 WHERE rowid = 40",
        "hole in the decision grid": "DELETE FROM signal WHERE delay = 50 AND t = (SELECT MIN(t) + 50000 FROM signal)",
        "duplicate fill": "INSERT INTO fill SELECT * FROM fill WHERE rowid = 9",
        "impossible book marked valid": "UPDATE signal SET ask = bid WHERE rowid = 40",
        "decision without both possible fills": "DELETE FROM fill WHERE rowid = 30",
    }
    for rule, damage in defects.items():
        db.execute("SAVEPOINT s")
        db.execute(damage)
        assert audit.violations(db)[rule], rule
        db.execute("ROLLBACK TO s")


def test_stages_lock_the_holdout(synthetic, tmp_path, monkeypatch):
    days = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]
    synthetic(days, lag_steps=5, strict=(False, True))
    monkeypatch.setattr(study, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(study, "FROZEN", tmp_path / "reports" / "frozen.json")
    monkeypatch.setattr(data, "FEED_DELAYS", [0, 500])
    monkeypatch.setattr(study, "TRAIN", days[:3])
    monkeypatch.setattr(study, "VALIDATION", days[3:4])
    monkeypatch.setattr(study, "HOLDOUT", days[4:])
    for stage in (study.holdout, lambda: study.prepare("holdout")):
        with pytest.raises(SystemExit, match="Freeze"):
            stage()
    study.develop()
    study.freeze()
    with pytest.raises(SystemExit):
        study.develop()
    real = study.fingerprint()
    monkeypatch.setattr(study, "fingerprint", lambda: real | {"model.py": "edited"})
    with pytest.raises(SystemExit, match="model.py"):
        study.holdout()
    monkeypatch.setattr(study, "fingerprint", lambda: real)
    with pytest.raises(SystemExit, match="primary"):
        study.secondary()
    study.holdout()
    with pytest.raises(SystemExit, match="once"):
        study.holdout()
    study.secondary()
    out = json.loads((tmp_path / "reports" / "secondary.json").read_text())
    grid = {(g["spot_delay_ms"], g["swap_delay_ms"]): g["saving_bp"] for g in out["delay_grid"]}
    assert grid[0, 0] > 0.1 and abs(grid[0, 500]) < grid[0, 0] / 2  # a 500 ms old futures feed loses its 500 ms lead
