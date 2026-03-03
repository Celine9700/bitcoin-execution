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
    np.testing.assert_allclose(new.cost["split"], split, atol=1e-5)
    assert np.array_equal(new.fallback, old.fallback)


def test_clean_tables_pass_and_planted_faults_are_found(cache):
    assert not any(pipeline.violations(pipeline.connect(cache)).values())
    signal = cache / "raw" / "signal" / f"{DAYS[0]}-SPOT.parquet"
    good = pl.read_parquet(signal)
    row = pl.int_range(pl.len()) == 40
    late = good.with_columns(source_ts=pl.when(row).then(pl.col("t") + 1).otherwise("source_ts"))
    pipeline.write(late, signal)
    assert pipeline.violations(pipeline.connect(cache))["signal uses data from after its cutoff"]
    pipeline.write(good.filter(~row), signal)
    assert pipeline.violations(pipeline.connect(cache))["hole in the decision grid"]
    pipeline.write(good, signal)
    made = cache / "inputs" / f"{DAYS[0]}.parquet"
    frame = pl.read_parquet(made)
    pipeline.write(pl.concat([frame, frame.head(1)]), made)
    found = pipeline.violations(pipeline.connect(cache))
    assert found["duplicate input"] and found["sides without a partner"]


def test_folds_only_look_back():
    days = list(pipeline.sources())
    made = walk.folds(days)
    assert len(days) == 93 and days == sorted(days) and len(made) == 8
    for f in made:
        assert (len(f["train"]), len(f["validation"]), len(f["test"])) == (28, 7, 7)
        assert max(f["train"]) < min(f["validation"]) and max(f["validation"]) < min(f["test"])
    tested = [d for f in made for d in f["test"]]
    assert len(set(tested)) == 56 and tested == days[-56:]
    with pytest.raises(ValueError):
        walk.folds(days[:60])


@pytest.mark.parametrize("name", walk.FAMILIES)
def test_the_future_cannot_change_a_decision(cache, name):
    """Rewrite everything after a moment on the last day. Earlier inputs and decisions must stay identical."""
    build = walk.FAMILIES[name][0]
    train = [walk.Day(d, cache=cache) for d in DAYS[:3]]
    fitted = build(*walk.training(train), SMALL[name])
    before = walk.Day(DAYS[4], cache=cache)
    cut = int(before.t[len(before.t) // 2])
    for market in ("SPOT", "SWAP"):
