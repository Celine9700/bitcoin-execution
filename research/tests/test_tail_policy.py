"""Audit the optimizer without using a book, data cache, or learner."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from research.order_study import DESIGN, align_phases, check_dates, check_grid, classify, load
from research.tail_policy import Panel, coefficients, evaluate, expected_shortfall, solve


def panel(costs, cells=None, forced=None):
    n = len(costs)
