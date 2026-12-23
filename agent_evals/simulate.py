"""Check the gate against known truth, and work out what a suite can detect. Everything here is simulated."""

import numpy as np

from agent_evals.gate import ALPHA, FAIL, PASS, decide
from agent_evals.stats import bootstrap_interval, sign_flip_p

# Chance that an invented agent passes a task: many near 0 or 1, average about 0.67.
TASK_MIX = (0.8, 0.4)


def draw_diffs(rng, before, after, repeats):
    """Run both agents on every task and return the differences in passes."""
    return rng.binomial(repeats, after) - rng.binomial(repeats, before)


def no_change(rng, tasks, _):
    before = rng.beta(*TASK_MIX, tasks)
    return before, before, 0.0


def reshuffled(rng, tasks, _):
    """Three tasks in ten get a new pass chance from the same mix. The average does not move."""
    before = rng.beta(*TASK_MIX, tasks)
    after = np.where(rng.random(tasks) < 0.3, rng.beta(*TASK_MIX, tasks), before)
    return before, after, 0.0


def dropped(rng, tasks, drop):
    """Enough tasks break completely to lower the average by exactly `drop`."""
    before = rng.beta(*TASK_MIX, tasks)
    average = TASK_MIX[0] / sum(TASK_MIX)
    after = np.where(rng.random(tasks) < drop / average, 0.0, before)
    return before, after, -drop


def steady_dropped(rng, tasks, drop):
    """An agent that gives the same result every time, and always passes until some tasks break."""
    before = np.ones(tasks)
    return before, np.where(rng.random(tasks) < drop, 0.0, 1.0), -drop


SCENARIOS = {
    "no change": no_change,
    "reshuffled": reshuffled,
    "drop equal to the allowed drop": dropped,
    "same, for an agent with no randomness": steady_dropped,
}


def runs_as_units_p(diffs, repeats):
    """The mistake to avoid: treat every run as its own task. Used only for comparison."""
    singles = np.concatenate([np.sign(d) * np.ones(abs(d), int) for d in diffs])
    return sign_flip_p(singles) if len(singles) else 1.0


def check_gate(scenario, tasks, repeats, allowed_drop, trials, seed):
    """Share of simulated comparisons with each outcome, for a known true change."""
    rng = np.random.default_rng(seed)
    tally = dict.fromkeys(
        ("covered", "low_ok", "high_ok", "plain_low_ok", "plain_pass", "fail", "pass", "naive_fail"), 0
    )
    for _ in range(trials):
        before, after, truth = SCENARIOS[scenario](rng, tasks, allowed_drop)
        diffs = draw_diffs(rng, before, after, repeats)
        result = decide(diffs, repeats, allowed_drop)
        low_ok, high_ok = result["low"] <= truth, truth <= result["high"]
        tally["low_ok"] += low_ok
        tally["high_ok"] += high_ok
        tally["covered"] += low_ok and high_ok
        plain_low = bootstrap_interval(diffs, repeats, cautious=False)[0]
        tally["plain_low_ok"] += plain_low <= truth
        tally["plain_pass"] += plain_low > -allowed_drop
        tally["fail"] += result["verdict"] == FAIL
        tally["pass"] += result["verdict"] == PASS
        tally["naive_fail"] += runs_as_units_p(diffs, repeats) <= ALPHA
    return {
        "scenario": scenario, "tasks": tasks, "repeats": repeats, "allowed_drop": allowed_drop,
        "trials": trials, **{k: round(float(v) / trials, 4) for k, v in tally.items()},
    }  # fmt: skip


def fit_pass_chances(passes, repeats):
    """Beta distribution of the per-task pass chance, by matching mean and variance.

    Three passes out of three do not prove a pass chance of 1. This separates how much tasks
    really differ from the luck of a few runs.
    """
    rate = np.asarray(passes) / repeats
    mean = float(np.clip(rate.mean(), 0.01, 0.99))
    spread = mean * (1 - mean)
    # For a beta-binomial, variance of the rate = spread * (1 + (repeats - 1) * overlap) / repeats.
    overlap = (rate.var() * repeats / spread - 1) / (repeats - 1) if repeats > 1 else 0.5
    overlap = float(np.clip(overlap, 0.01, 0.99))
    total = 1 / overlap - 1
    return mean * total, (1 - mean) * total


def verdict_chances(passes, repeats, tasks, drop, allowed_drop, trials, seed):
    """Chance of each verdict if the candidate really lost `drop`, given how the baseline behaves."""
    rng = np.random.default_rng(seed)
    passes = np.asarray(passes)
    a, b = fit_pass_chances(passes, repeats)
    share_broken = min(1.0, drop / (passes.mean() / repeats))
    counts = {PASS: 0, FAIL: 0}
    for _ in range(trials):
        x = rng.choice(passes, tasks)
        before = rng.beta(a + x, b + repeats - x)
        after = np.where(rng.random(tasks) < share_broken, 0.0, before)
        verdict = decide(draw_diffs(rng, before, after, repeats), repeats, allowed_drop)["verdict"]
        if verdict in counts:
            counts[verdict] += 1
    return {"pass": counts[PASS] / trials, "fail": counts[FAIL] / trials}


def smallest_detectable_drop(passes, repeats, tasks, allowed_drop, power=0.8, trials=1000, seed=7):
    """Smallest true drop, in whole points, that the gate fails at least `power` of the time.

    Needs only the baseline, so it can be read before the candidate is run.
    """
    ceiling = int(100 * np.mean(passes) / repeats)
    for points in range(1, ceiling + 1):
        chances = verdict_chances(passes, repeats, tasks, points / 100, allowed_drop, trials, seed + points)
        if chances["fail"] >= power:
            return points
    return None
