"""Robust, tail-constrained action mixtures for a mandatory order.

The risk distribution includes both the order and the action draw. Replacing
each draw by its conditional mean would falsely diversify a single parent.
"""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog


@dataclass(frozen=True)
class Panel:
    # Rows are side-specific parent orders. Columns are immediate, split, wait.
    costs: np.ndarray
    cells: np.ndarray
    forced: np.ndarray

    def __post_init__(self):
        n = len(self.costs)
        if not n or self.costs.shape != (n, 3) or not np.isfinite(self.costs).all():
            raise ValueError("Expected finite costs for three actions")
        if (self.cells.shape != (n,) or self.forced.shape != (n,)
                or self.forced.dtype != bool or not np.issubdtype(self.cells.dtype, np.integer)
                or (self.cells < 0).any()):
            raise ValueError("Invalid state or fallback flags")

    def weights(self, policy):
        p = policy[self.cells].copy()
        p[self.forced] = [1, 0, 0]
        return p


def expected_shortfall(cost, weights, mass=0.05):
    """Mean of the highest-cost mass, splitting the boundary atom exactly."""
    cost, weights = np.asarray(cost, float).ravel(), np.asarray(weights, float).ravel()
    if (not 0 < mass <= 1 or cost.shape != weights.shape or (weights < 0).any()
            or not np.isfinite(cost).all() or not np.isfinite(weights).all() or weights.sum() <= 0):
        raise ValueError("Invalid cost distribution")
    order = np.argsort(-cost)
    w = weights[order] / weights.sum()
    shares = np.diff(np.minimum(np.cumsum(w), mass), prepend=0.0)
    return float(shares @ cost[order] / mass)


def coefficients(panel, size, mass):
    """Affine incremental cost and ES upper bound relative to immediate.

    The anchor is the immediate order's empirical (1-mass) quantile. At that
    anchor its own ES bound is exact, including in the presence of ties.
    """
    cost = panel.costs
    z = np.quantile(cost[:, 0], 1 - mass, method="inverted_cdf")

    def delta(values):
        out = np.zeros((size, 3))
        diff = values - values[:, :1]
        diff[panel.forced] = 0
        np.add.at(out, panel.cells, diff)
        return out.ravel() / len(values)

    return delta(cost), delta(np.maximum(cost - z, 0)) / mass


def solve(panels, size, mass, budget, min_count):
    """Maximize the worst paired mean saving across all calibration scenarios."""
    if not panels or size < 1 or not 0 < mass <= 1 or budget < 0 or min_count < 1:
        raise ValueError("Invalid calibration design")
    constraints, limits = [], []
    supported = np.ones(size, dtype=bool)
    for panel in panels:
        if panel.cells.max() >= size:
            raise ValueError("Unknown cell")
        count = np.bincount(panel.cells[~panel.forced], minlength=size)
        supported &= count >= min_count
        cost, tail = coefficients(panel, size, mass)
        constraints.extend((np.r_[cost, 1], np.r_[tail, 0]))
        limits.extend((0, budget))
    # A policy exists even at zero budget. The immediate action has zero deltas.
    bounds = [(0, None if ok or a == 0 else 0) for ok in supported for a in range(3)]
    simplex = np.column_stack([np.repeat(np.eye(size), 3, axis=1), np.zeros(size)])
    fit = linprog(np.r_[np.zeros(size * 3), -1], A_ub=constraints, b_ub=limits,
                  A_eq=simplex, b_eq=np.ones(size), bounds=bounds + [(None, None)],
                  method="highs", options={"primal_feasibility_tolerance": 1e-9,
                                           "dual_feasibility_tolerance": 1e-9})
    if not fit.success:
        raise RuntimeError(fit.message)
    weights = np.clip(fit.x[:-1].reshape(size, 3), 0, 1)
    weights /= weights.sum(axis=1, keepdims=True)
    # Verify feasibility on the actual weights returned, after roundoff cleanup.
    achieved = np.asarray(constraints)[:, :-1] @ weights.ravel()
    if np.max(achieved[1::2]) > budget + 1e-8 or np.max(achieved[::2]) > fit.fun + 1e-8:
        raise ArithmeticError("Policy violates a scenario constraint")
    # Price the budget and the adverse calibration scenarios. Any simplex
    # weights lambda and nonnegative mu give a dual upper bound. Recompute it
    # independently by maximizing the priced gain in each allowed state.
    dual = np.maximum(-fit.ineqlin.marginals, 0)
    lam, mu = dual[::2], dual[1::2]
    if lam.sum() <= 0:
        raise ArithmeticError("Missing scenario weights")
    lam /= lam.sum()
    priced = -(dual @ np.asarray(constraints)[:, :-1]).reshape(size, 3)
    upper = float(budget * mu.sum() + priced[supported].max(axis=1).sum())
    lower = float(-max(achieved[::2]))
    if abs(upper - lower) > 1e-8:
        raise ArithmeticError("Nonzero primal-dual gap")
    return weights, {"worst_saving_bp": lower, "dual_upper_bp": upper,
                     "scenario_weights": lam.tolist(), "tail_prices": mu.tolist(),
                     "max_extra_es_bound_bp": float(max(achieved[1::2])),
                     "unsupported_cells": np.flatnonzero(~supported).tolist()}


def evaluate(panel, weights, mass):
    """Actual empirical ES and mean under a policy, without simulated coin flips."""
    if (weights.shape != panel.costs.shape or (weights < 0).any()
            or not np.allclose(weights.sum(axis=1), 1, atol=1e-10, rtol=0)):
        raise ValueError("Invalid action probabilities")
    if np.any(weights[panel.forced, 0] != 1):
        raise ValueError("Forced orders must execute immediately")
    mean = np.sum(weights * panel.costs, axis=1)
    es = expected_shortfall(panel.costs, weights, mass)
    now = panel.costs[:, 0]
    return {"mean_bp": float(mean.mean()), "es_bp": es,
            "saving_bp": float((now - mean).mean()),
            "extra_es_bp": es - expected_shortfall(now, np.ones_like(now), mass),
            "action_share": weights.mean(axis=0).tolist()}
