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
