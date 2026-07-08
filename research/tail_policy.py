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
