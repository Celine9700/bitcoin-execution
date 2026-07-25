"""Audit the optimizer without using a book, data cache, or learner."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from research.order_study import DESIGN, align_phases, check_dates, check_grid, classify, load
from research.tail_policy import Panel, coefficients, evaluate, expected_shortfall, solve


def panel(costs, cells=None, forced=None):
    n = len(costs)
    return Panel(np.asarray(costs, float), np.zeros(n, int) if cells is None else np.asarray(cells),
                 np.zeros(n, bool) if forced is None else np.asarray(forced, bool))


def test_fractional_tail_and_ties():
    # The worst 5% contains the whole 3% atom and 2% from the tied 15s.
    assert expected_shortfall([3, 15, 20, 15], [90, 4, 3, 3]) == pytest.approx(18)
    assert expected_shortfall([5, 10, 200], [1, 1, 0], 1) == pytest.approx(7.5)
    with pytest.raises(ValueError):
        expected_shortfall([0, 1], [1, -1])


def test_do_not_average_away_randomized_tail():
    p = panel([[0, 0, 100]])
    result = evaluate(p, np.array([[.99, 0, .01]]), .05)
    assert result["mean_bp"] == pytest.approx(1)
    assert result["es_bp"] == pytest.approx(20)


def test_mixture_hedges_opposite_scenarios_and_matches_dual_bound():
    a, b = panel([[0, -2, 1]]), panel([[0, 1, -2]])
    # Tail charge is exactly 10 at the optimum. Use a slack limit so the
    # scenario multipliers are unique, even though the optimizer is indifferent.
    p, info = solve([a, b], size=1, mass=.05, budget=11, min_count=1)
    np.testing.assert_allclose(p[0], [0, .5, .5], atol=1e-10)
    assert info["worst_saving_bp"] == pytest.approx(.5)
    assert info["dual_upper_bp"] == pytest.approx(.5)
    assert info["scenario_weights"] == pytest.approx([.5, .5])


def test_price_of_a_binding_tail_budget():
    # One bad delayed outcome (+1) and one good (-3). Split is dominated.
    a = panel([[0, 2, 1], [0, 2, -3]])
    p, info = solve([a], size=1, mass=.5, budget=.25, min_count=1)
    np.testing.assert_allclose(p[0], [.75, 0, .25], atol=1e-10)
    assert info["tail_prices"] == pytest.approx([1.])
    assert info["worst_saving_bp"] == pytest.approx(.25)
    assert info["dual_upper_bp"] == pytest.approx(.25)
    assert evaluate(a, a.weights(p), .5)["extra_es_bp"] == pytest.approx(.25)


def test_minimum_count_and_forced_orders():
    a = panel([[1, 0, -1]] * 4, [0, 0, 1, 1], [0, 0, 1, 0])
    p, info = solve([a], 3, .05, 0, 2)
    assert info["unsupported_cells"] == [1, 2]
    assert a.weights(p)[:, 0].tolist() == [0, 0, 1, 1]
    assert info["worst_saving_bp"] == pytest.approx(1)
    with pytest.raises(ValueError, match="Forced"):
        evaluate(a, np.tile([0., 0., 1.], (4, 1)), .05)


def test_fixed_anchor_is_conservative_for_discrete_orders():
    rng = np.random.default_rng(379)
    for mass in (.05, .2, .5):
        for n in (11, 37, 150):
            a = panel(rng.integers(-2, 4, (n, 3)), rng.integers(0, 3, n), rng.random(n) < .2)
            p = rng.dirichlet([1, 1, 1], 3)
            actual = evaluate(a, a.weights(p), mass)
            delta, bound = coefficients(a, 3, mass)
            assert actual["saving_bp"] == pytest.approx(-delta @ p.ravel())
            assert actual["extra_es_bp"] <= bound @ p.ravel() + 1e-10


def test_certificate_only_covers_restricted_program():
    a = panel([[0, 0, -20], [0, 0, 8], [10, 10, 8], [10, 10, 8]])
    _, cert = solve([a], 1, .5, 0, 1)
    assert cert["dual_upper_bp"] == pytest.approx(0)
    # Waiting on all orders passes exact ES, but fails the sufficient bound.
    exact = evaluate(a, np.tile([0., 0., 1.], (4, 1)), .5)
    assert exact["extra_es_bp"] == pytest.approx(-2)
    assert exact["saving_bp"] == pytest.approx(4)


def test_missing_record_is_not_a_zero_fill():
    t = np.array([65000, 70000, 75000, 80000])
    signals = [{"t": t, "warm": np.ones_like(t)}] * 2
    fills = {50: {"t": t[:3]}, 1050: {"t": t[:3]}}
    np.testing.assert_array_equal(check_grid(signals, fills, 80000, 5000), t[:3])
    fills[1050]["t"] = t[[0, 2]]
    with pytest.raises(ValueError, match="Missing arrival"):
        check_grid(signals, fills, 80000, 5000)


def test_phase_pairing_uses_common_warm_origins():
    a = SimpleNamespace(t=np.array([5000, 10000]), scorable=np.array([True, True]))
    b = SimpleNamespace(t=np.array([250, 5250, 10250]), scorable=np.array([True, True, True]))
    assert align_phases({0: a, 250: b}) == {"common_origins": 2, "excluded": {0: 0, 250: 1}}
    assert b.scorable.tolist() == [False, True, True]


def test_unseen_outcomes_cannot_change_decisions():
    score, vol = np.array([1., 2., 3.]), np.array([.01, .02, .04])
    bins = classify(score, vol, np.array([1.5]), .025)
    assert bins.tolist() == [0, 2, 3]
    a, b = (panel(np.full((3, 3), cost), bins) for cost in (-1e6, 1e6))
    p = np.random.default_rng(2).dirichlet([1, 1, 1], 4)
    np.testing.assert_array_equal(a.weights(p), b.weights(p))


def test_forbidden_dates_rejected_before_io():
    cfg = json.loads(DESIGN.read_text(encoding="utf-8"))
    check_dates(cfg)
    with pytest.raises(ValueError):
        check_dates({**cfg, "inspect": ["2026-10-10"]})
    with pytest.raises(ValueError):
        load(None, "2026-10-10", {}, {})
    with pytest.raises(ValueError):
        load(None, "2026-10-05", {}, {}, phase=500)
