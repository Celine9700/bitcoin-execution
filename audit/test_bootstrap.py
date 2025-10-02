"""Independent, synthetic checks of the release 2 moving-block bootstrap.

Run from the repository root with python -B -m pytest -q -p no:cacheprovider audit/test_bootstrap.py

Only the release module and protocol are loaded. These tests verify the
calculation for an ordered series of retained days, not its sampling coverage.
In particular, skipped calendar dates are invisible once dates are discarded.
"""
import importlib.util
from itertools import combinations, product
from math import ceil
from pathlib import Path
from statistics import fmean, quantiles
import sys
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest


@pytest.fixture(scope="module")
def release():
    # The production file prepends a directory to sys.path and imports flat
    # module names. Keep the test independent of other suites and all caches.
    path = Path(__file__).resolve().parents[1] / "execution" / "release2" / "release2.py"
    spec = importlib.util.spec_from_file_location("_audited_release2", path)
    module = importlib.util.module_from_spec(spec)
    stubs = {"data": SimpleNamespace(load=None, ORDER=0), "model": SimpleNamespace(), "study": SimpleNamespace()}
    with patch.object(sys, "path", sys.path.copy()), patch.dict(sys.modules, stubs):
        spec.loader.exec_module(module)
    return module


def reference_draws(days, block, starts):
    # Materialize the actual overlapping windows and concatenate chosen
    # windows left to right. Only the last one can be partially retained.
    windows = [days[i:i + block] for i in range(len(days) - block + 1)]
    return [fmean([x for i in row for x in windows[i]][:len(days)]) for row in starts]


def enumerate_draws(release, days, block):
    count = len(days) - block + 1
    starts = list(product(range(count), repeat=ceil(len(days) / block)))
    expected = reference_draws(days, block, starts)
    # Inject every possible sequence of starts once. The resampler still
    # constructs its own blocks and has to request exactly the right support.
    with patch.object(release.np.random, "default_rng") as rng:
        integers = rng.return_value.integers
        integers.return_value = np.array(starts)
        actual = release.resample(days, block, draws=len(starts))
        integers.assert_called_once_with(0, count, (len(starts), len(starts[0])))
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-14)
    return expected


@pytest.mark.parametrize("n,block", [(3, 1), (5, 2), (7, 3), (8, 3), (9, 7), (4, 4)])
def test_every_possible_resample(release, n, block):
    enumerate_draws(release, [(-2) ** i for i in range(n)], block)


def test_boundary_weight_and_null_centering(release):
    # With non-circular blocks the endpoints can be underweighted. The null
    # transform draw - sample mean need not itself have zero finite-sample mean.
    days = [0, 0, 0, 4]
    draws = enumerate_draws(release, days, 3)
    assert draws == [0, 0, 1, 1]
    assert fmean(draws) - fmean(days) == -.5


@pytest.mark.parametrize("block", [1, 3, 7])
def test_seeded_percentile_interval_and_two_sided_test(release, block):
    # The mean is exactly 0.5. The two null tails therefore start at uncentred
    # bootstrap means 0 and 1, including ties. Only the PRNG stream is shared.
    days = [(23 * i) % 43 - 21 for i in range(1, 43)]
    assert fmean(days) == .5
    starts = np.random.default_rng(20261224).integers(43 - block, size=(10000, 42 // block))
    means = reference_draws(days, block, starts)
    points = quantiles(means, n=40, method="inclusive")
    extremes = sum(m <= 0 or m >= 1 for m in means)
    expected = {
        "days": 42, "days_above_zero": 21, "mean_bp": .5,
        "low_bp": points[0], "high_bp": points[-1], "p": (1 + extremes) / 10001,
    }
    assert release.estimate(days, block) == pytest.approx(expected, abs=1e-12, rel=0)


def test_p_value_ties_symmetry_and_monte_carlo_floor(release):
    assert release.estimate([0] * 9)["p"] == 1
    assert release.estimate([-5] * 9)["p"] == pytest.approx(1 / 10001)
    days = [-3, 2, 8, 1, -2, 3, -5, 4]
    a, b = release.estimate(days), release.estimate([-x for x in days])
    assert 0 < a["p"] == b["p"] < 1
    assert (a["low_bp"], a["high_bp"]) == pytest.approx((-b["high_bp"], -b["low_bp"]))


@pytest.mark.parametrize("ps", [(.037,), (.2, .001, .07), (.01, .04, .03),
                                 (.02, .02, .01), (.99, .7, 1.), (.13, .08, 0., .6)])
def test_holm_against_all_bonferroni_intersections(release, ps):
    # Independent closed testing formulation. No sorting or step-down loop.
    expected = [0.] * len(ps)
    for k in range(1, len(ps) + 1):
        for subset in combinations(range(len(ps)), k):
            local = min(1., k * min(ps[i] for i in subset))
            for i in subset:
                expected[i] = max(expected[i], local)
    assert release.holm(ps) == pytest.approx(expected)


def test_paired_days_and_strict_hurdle(release):
    report = {"days": {
        "day_one": {"mean_cost_bp": {"spot": 2, "both": 1}, "decisions": 1},
        "day_two": {"mean_cost_bp": {"spot": 10, "both": 12}, "decisions": 300},
    }}
    assert release.daily(report, "spot", "both") == [1, -2]
    for low, high in [(0, .02), (.02, .025)]:
        assert release.verdict({"low_bp": low, "high_bp": high}) == "inconclusive"


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_missing_daily_observation_cannot_generate_a_significant_p_value(release, bad):
    with pytest.raises(ValueError):
        release.estimate([bad, 1., 2., 3.])


@pytest.mark.parametrize("block", [0, -1, 5])
def test_reject_impossible_blocks(release, block):
    with pytest.raises(ValueError):
        release.estimate([1., 2., 3., 4.], block=block)
