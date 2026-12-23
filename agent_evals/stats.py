"""Paired statistics for two runs over the same tasks. No random numbers are used here.

Every function works on `diffs`: one whole number per task, the candidate's passes minus the
baseline's passes. With 3 repeats each number is between -3 and 3.
"""

import numpy as np

CONFIDENCE = 0.90  # two-sided, so each end is a one-sided 95% limit


def bootstrap_distribution(diffs, repeats):
    """Exact distribution of the sum of a resampled suite, as (sums, probabilities).

    A bootstrap draws n tasks with replacement and adds up their differences. There are only
    2 * repeats + 1 possible differences, so the distribution of that sum is the one-task
    distribution convolved with itself n times. Drawing 10,000 random suites approximates this.
    """
    n = len(diffs)
    one_task = np.bincount(np.asarray(diffs) + repeats, minlength=2 * repeats + 1) / n
    return np.arange(-repeats * n, repeats * n + 1), _convolution_power(one_task, n)


def _convolution_power(one, n):
    """`one` convolved with itself n times, by repeated squaring."""
    result = np.array([1.0])
    while n:
        if n % 2:
            result = np.convolve(result, one)
        n //= 2
        if n:
            one = np.convolve(one, one)
    return result


def bootstrap_interval(diffs, repeats, confidence=CONFIDENCE, cautious=True):
    """Interval for the change in pass rate, as fractions (0.05 means 5 points).

    A suite with no flipped tasks would give a plain bootstrap interval of zero width, and a tiny
    suite would then pass anything. So each end assumes one more task than was seen: the lower end
    one more full loss, the upper end one more full win.
    """
    tail = (1 - confidence) / 2
    extra = [repeats] if cautious else []
    low = _quantile([*diffs, *(-e for e in extra)], repeats, tail)
    high = _quantile([*diffs, *extra], repeats, 1 - tail)
    return low, high


def _quantile(diffs, repeats, q):
    sums, probabilities = bootstrap_distribution(diffs, repeats)
    return float(sums[np.searchsorted(np.cumsum(probabilities), q)] / (len(diffs) * repeats))


def sign_flip_p(diffs):
    """Exact one-sided p-value for "the candidate is worse".

    If nothing changed, each task's difference was as likely to have the opposite sign. So the
    p-value is the share of all 2^n sign patterns with a sum as low as the one observed. With one
    repeat this is McNemar's exact test.
    """
    diffs = np.asarray(diffs)
    distribution, reach = np.array([1.0]), 0
    for size in range(1, int(np.abs(diffs).max(initial=0)) + 1):
        count = int((np.abs(diffs) == size).sum())
        one_task = np.zeros(2 * size + 1)
        one_task[[0, -1]] = 0.5
        distribution = np.convolve(distribution, _convolution_power(one_task, count))
        reach += count * size
    return float(min(1.0, distribution[: int(diffs.sum()) + reach + 1].sum()))
