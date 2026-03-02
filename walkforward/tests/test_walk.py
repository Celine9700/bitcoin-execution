import numpy as np
import polars as pl
import pytest

import data
import model as release1
import pipeline
import walk
from conftest import DAYS

SMALL = {"ridge": 0.01, "boosted_trees": 7, "neural_network": 16}


def test_polars_inputs_match_release_1(cache):
    """Two separate implementations of the same definitions, on every column and outcome."""
    old = release1.Day(data.load(DAYS[1], "SPOT"), data.load(DAYS[1], "SWAP"), DAYS[1])
    new = walk.Day(DAYS[1], cache=cache)
    assert np.array_equal(new.t, old.t) and len(new.t) > 200
    assert set(new.names) == set(old.x["spot_swap_ridge"]) and len(new.names) == 17
    for i, name in enumerate(new.names):
        np.testing.assert_allclose(new.x[:, i].reshape(2, -1), old.x["spot_swap_ridge"][name], rtol=1e-5, atol=1e-5, err_msg=name)
    for ours, theirs in (("now", "now"), ("later", "later")):
        np.testing.assert_allclose(new.cost[ours], old.cost[theirs], atol=1e-5)
    split, _ = release1.outcome(old, "equal_split")
