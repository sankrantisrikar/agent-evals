"""The gate: pair two runs by task and return pass, fail or not enough evidence."""

import numpy as np

from agent_evals.stats import CONFIDENCE, bootstrap_interval, sign_flip_p

ALPHA = 0.05
PASS, FAIL, UNSURE = "pass", "fail", "not enough evidence"
EXIT_CODES = {PASS: 0, FAIL: 1, UNSURE: 2}


class NotComparable(Exception):
    """The two runs cannot be paired. This is an error, never a pass."""


def pass_counts(run):
    """{task: number of passes}, after checking that every task ran every repeat once."""
    seen, counts = set(), {}
    for episode in run["episodes"]:
        key = (episode["task"], episode["repeat"])
        if key in seen:
            raise NotComparable(f"{run['config']}: task {key[0]} repeat {key[1]} appears twice")
        seen.add(key)
        counts[episode["task"]] = counts.get(episode["task"], 0) + bool(episode["passed"])
    expected = {(task, repeat) for task in counts for repeat in range(run["repeats"])}
    if not counts or seen != expected:
        raise NotComparable(f"{run['config']}: {len(expected - seen)} results are missing")
    return counts


def pair(baseline, candidate):
    """Task ids and the per-task difference in passes."""
    for field, meaning in (("tasks_version", "task sets"), ("split", "splits"), ("source", "sources"),
                           ("repeats", "numbers of repeats")):  # fmt: skip
        if baseline[field] != candidate[field]:
            raise NotComparable(f"different {meaning}: {baseline[field]} and {candidate[field]}")
    before, after = pass_counts(baseline), pass_counts(candidate)
    if before.keys() != after.keys():
        lost = len(before.keys() - after.keys())
        added = len(after.keys() - before.keys())
        raise NotComparable(f"the candidate is missing {lost} tasks and has {added} extra")
    ids = sorted(before)
    return ids, np.array([after[i] - before[i] for i in ids])


def decide(diffs, repeats, allowed_drop):
    """Apply the gate rule to paired differences. `allowed_drop` is a fraction, such as 0.05."""
    diffs = np.asarray(diffs)
    low, high = bootstrap_interval(diffs, repeats)
    p = sign_flip_p(diffs)
    if low > -allowed_drop:
        verdict = PASS
    elif p <= ALPHA:
        verdict = FAIL
    else:
        verdict = UNSURE
    return {
        "verdict": verdict,
        "tasks": len(diffs),
        "repeats": repeats,
        "change": float(np.mean(diffs) / repeats),
        "low": float(low),
        "high": float(high),
        "p_worse": p,
        "allowed_drop": allowed_drop,
        "confidence": CONFIDENCE,
        "worse_tasks": int((diffs < 0).sum()),
        "better_tasks": int((diffs > 0).sum()),
    }


def compare(baseline, candidate, allowed_drop):
    _, diffs = pair(baseline, candidate)
    return decide(diffs, baseline["repeats"], allowed_drop)
