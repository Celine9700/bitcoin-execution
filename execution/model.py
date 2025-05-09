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
