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
