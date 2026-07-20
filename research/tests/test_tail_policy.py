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
