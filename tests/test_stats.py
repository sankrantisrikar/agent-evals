"""The statistics against brute force, textbook formulas and random resampling."""

import itertools
import math

import numpy as np
import pytest

from agent_evals.stats import bootstrap_distribution, bootstrap_interval, sign_flip_p


def test_exact_bootstrap_equals_listing_every_resample():
    diffs, repeats = [-1, 0, 2, -2], 2
    sums, probabilities = bootstrap_distribution(diffs, repeats)
    listed = [sum(draw) for draw in itertools.product(diffs, repeat=4)]
    for total, probability in zip(sums, probabilities, strict=True):
        assert probability == pytest.approx(listed.count(total) / 4**4)


def test_exact_bootstrap_agrees_with_random_resampling():
    rng = np.random.default_rng(1)
    diffs = rng.integers(-3, 4, 120)
    draws = rng.choice(diffs, (40_000, len(diffs))).mean(axis=1) / 3
    low, high = bootstrap_interval(diffs, 3, cautious=False)
    assert low == pytest.approx(np.quantile(draws, 0.05), abs=0.004)
    assert high == pytest.approx(np.quantile(draws, 0.95), abs=0.004)


@pytest.mark.parametrize("diffs", [[-1, -1, 2, 0, -3], [1, 1, 1], [-2, -2, -1, -3, 1, 0]])
def test_sign_flip_equals_listing_every_sign_pattern(diffs):
    patterns = itertools.product((-1, 1), repeat=len(diffs))
    sums = [sum(s * abs(d) for s, d in zip(signs, diffs, strict=True)) for signs in patterns]
    assert sign_flip_p(diffs) == pytest.approx(sum(s <= sum(diffs) for s in sums) / len(sums))


def test_one_repeat_is_mcnemars_exact_test():
    diffs = [-1] * 9 + [1] * 2 + [0] * 50
    binomial = sum(math.comb(11, k) for k in range(3)) / 2**11
    assert sign_flip_p(diffs) == pytest.approx(binomial)


def test_no_flipped_tasks():
    assert sign_flip_p([0] * 20) == 1.0
    assert bootstrap_interval([0] * 20, 1, cautious=False) == (0, 0)
    low, high = bootstrap_interval([0] * 20, 1)
    assert low < -0.05 and high > 0.05


def test_interval_is_symmetric_and_narrows_with_more_tasks():
    low, high = bootstrap_interval([-1, 1, 0, 0] * 10, 1)
    assert low == pytest.approx(-high)
    wide = np.subtract(*bootstrap_interval([-1, 1, 0, 0] * 10, 1))
    narrow = np.subtract(*bootstrap_interval([-1, 1, 0, 0] * 40, 1))
    assert abs(narrow) < abs(wide) * 0.6
