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
        path = cache / "raw" / "signal" / f"{DAYS[4]}-{market}.parquet"
        prices = [c for c in ("bid", "ask", "mid2", "mid2_100ms", "mid2_1s")]
        frame = pl.read_parquet(path)
        pipeline.write(frame.with_columns(pl.when(pl.col("t") > cut).then(pl.col(p) * 2 + pl.col("t") % 97).otherwise(pl.col(p)) for p in prices), path)
    made = pipeline.inputs(DAYS[4], cache)
    pipeline.write(made, cache / "inputs" / f"{DAYS[4]}.parquet")
    after = walk.Day(DAYS[4], cache=cache)
    early = np.tile(before.t <= cut, 2)
    assert np.allclose(before.x[early], after.x[early], atol=1e-5) and not np.allclose(before.x[~early], after.x[~early])
    np.testing.assert_allclose(fitted.predict(before.x[early]), fitted.predict(after.x[early]), atol=1e-4)
    # The same training days give the same model again.
    again = build(*walk.training(train), SMALL[name])
    np.testing.assert_allclose(again.predict(before.x), fitted.predict(before.x), atol=1e-6)


@pytest.mark.parametrize("name", walk.FAMILIES)
def test_every_model_learns_an_obvious_lead(cache, name):
    days = [walk.Day(d, cache=cache) for d in DAYS]
    x, y = walk.training(days[:4])
    repeat = 40 if name == "neural_network" else 1  # these days are short, and the network needs a normal number of steps
    fitted = walk.FAMILIES[name][0](np.tile(x, (repeat, 1)), np.tile(y, repeat), SMALL[name])
    test = days[4]
    learned = walk.costs(test, "model", walk.decide(fitted, test.x)).mean()
    assert learned < min(walk.costs(test, p).mean() for p in walk.SIMPLE) - 0.1


def test_costs_by_hand():
    day = object.__new__(walk.Day)
    day.cost = {"now": np.array([[1., 2., 3.], [4., 5., 6.]]), "later": np.array([[0., 9., 0.], [0., 0., 0.]]), "split": np.full((2, 3), .5)}
    day.fallback, day.scored = np.array([False, False, True]), np.array([True, False, True])
    waits = np.array([[True, True, True], [False, True, True]])
    # Column 1 is not scored. Column 2 must trade at once whatever the model says.
    assert walk.costs(day, "model", waits).tolist() == [[1, 4], [5, 7]]
    assert walk.costs(day, "delayed").tolist() == [[1, 4], [1, 7]]
    assert walk.costs(day, "equal_split").tolist() == [[1.5, 4], [1.5, 7]]
    assert walk.tail([np.arange(100.)]) == 97


def test_older_data_keeps_the_price_and_trades_at_once_when_missing(cache):
    now, then = walk.Day(DAYS[4], cache=cache), walk.Day(DAYS[4], 250, cache)
    class Always:
        def predict(self, x):
            return np.full(len(x), -1.0)
    assert walk.late_cost(now, then, Always()) == pytest.approx(walk.costs(now, "delayed").mean(), abs=0.05)
    then.t = then.t + 1
    assert walk.late_cost(now, then, Always()) == pytest.approx(walk.costs(now, "immediate").mean())
