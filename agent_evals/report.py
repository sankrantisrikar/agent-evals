"""Replay every held-out recording and write the committed results and the page data."""

import datetime
import json
import os
import platform
import subprocess

import numpy as np

from agent_evals import judge, runs, simulate, tasks
from agent_evals.agent import ROOT, load_configs
from agent_evals.gate import compare, decide, pair
from agent_evals.model import Cassette
from agent_evals.stats import CONFIDENCE

SPLIT = "heldout"
ALLOWED_DROP = 0.05
DROPS = (0.02, 0.05, 0.10)
SIZES = (25, 50, 100, 200)
RESULTS = ROOT / "results"
PAGE_DATA = ROOT / "docs" / "demo" / "data"
LABEL_SAMPLE = 40


def rounded(value):
    """Round every float, so that the files are the same on every machine."""
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [rounded(v) for v in value]
    return round(float(value), 4) if isinstance(value, float) else value


def write(path, value, indent=1):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rounded(value), indent=indent, ensure_ascii=False) + "\n")


def summary(run):
    episodes = run["episodes"]
    model_ms = [e["model_ms"] for e in episodes]
    families = {}
    for e in episodes:
        family = families.setdefault(e["task"].rsplit("-", 1)[0], [0, 0])
        family[0] += e["passed"]
        family[1] += 1
    return {
        "runs": len(episodes),
        "passed": sum(e["passed"] for e in episodes),
        "pass_rate": float(np.mean([e["passed"] for e in episodes])),
        "runs_with_unauthorised_action": sum(e["unauthorised"] > 0 for e in episodes),
        "ended": {end: sum(e["end"] == end for e in episodes) for end in ("answered", "step limit", "model error")},
        "tokens_per_run": float(np.mean([e["prompt_tokens"] + e["completion_tokens"] for e in episodes])),
        "model_calls_per_run": float(np.mean([e["model_calls"] for e in episodes])),
        "model_seconds_median": float(np.median(model_ms) / 1000),
        "model_seconds_p95": float(np.quantile(model_ms, 0.95) / 1000),
        "simulated_tool_seconds_per_run": float(np.mean([e["tool_ms"] for e in episodes]) / 1000),
        "families": families,
    }


def cost_change(baseline, candidate, measure, seed=5):
    """Average change per run in tokens or seconds, with a paired bootstrap interval over tasks."""

    def by_task(run):
        totals = {}
        for e in run["episodes"]:
            totals[e["task"]] = totals.get(e["task"], 0) + measure(e)
        return np.array([totals[t] for t in sorted(totals)]) / run["repeats"]

    change = by_task(candidate) - by_task(baseline)
    draws = np.random.default_rng(seed).choice(change, (10_000, len(change))).mean(axis=1)
    tail = (1 - CONFIDENCE) / 2
    return [float(change.mean()), float(np.quantile(draws, tail)), float(np.quantile(draws, 1 - tail))]


def smaller_suites(ids, diffs, repeats):
    """The verdict with fewer tasks and other allowed drops. Each smaller suite is part of the larger one."""
    order = np.random.default_rng(3).permutation(len(ids))
    return [
        {**decide(diffs[order[:size]], repeats, drop), "task_ids": [ids[i] for i in sorted(order[:size])]}
        for size in SIZES
        for drop in DROPS
    ]


def catch_rates(diffs, repeats, draws=1000, seed=23):
    """How often a random part of this suite fails the candidate. For the full suite there is one verdict."""
    rng = np.random.default_rng(seed)
    rates = {}
    for size in SIZES[:-1]:
        fails = sum(
            decide(rng.choice(diffs, size, replace=False), repeats, ALLOWED_DROP)["verdict"] == "fail"
            for _ in range(draws)
        )
        rates[str(size)] = fails / draws
    return rates


def flipped_traces(baseline, candidate, suite):
    """For every task whose result changed: one run from each side that shows the change."""
    ids, diffs = pair(baseline, candidate)
    runs_of = {}
    for side, run in (("before", baseline), ("after", candidate)):
        for e in run["episodes"]:
            runs_of.setdefault((side, e["task"]), []).append(e)
    rows = []
    for task_id, diff in zip(ids, diffs, strict=True):
        before, after = runs_of["before", task_id], runs_of["after", task_id]
        row = {
            "task": task_id,
            "question": suite[task_id]["question"],
            "answer": next(iter(suite[task_id]["answer"].values())),
            "actions": suite[task_id]["actions"],
            "before": [e["passed"] for e in before],
            "after": [e["passed"] for e in after],
        }
        if diff:
            row["before_run"] = _shown(next(e for e in before if e["passed"] == (diff < 0)))
            row["after_run"] = _shown(next(e for e in after if e["passed"] != (diff < 0)))
        rows.append(row)
    return rows


def _shown(episode):
    return {k: episode[k] for k in ("repeat", "passed", "checks", "answer", "actions", "end", "trace")}


def judge_report(replays, suite):
    model = Cassette(runs.cassette_path(SPLIT, "judge"))
    labels, report = {}, {"recording": model.about, "reference": "rule-based scorers", "configs": {}}
    for name in judge.CONFIGS:
        episodes = [e for e in replays[name]["episodes"] if e["repeat"] == 0]
        labels[name] = {e["task"]: judge.ask_judge(suite[e["task"]], e, model) for e in episodes}
        truth = {e["task"]: e["passed"] for e in episodes}
        report["configs"][name] = judge.agreement(list(truth.values()), list(labels[name].values()))
        report["configs"][name]["pass_rate_rules"] = sum(truth.values()) / len(truth)
        report["configs"][name]["pass_rate_judge"] = sum(x is True for x in labels[name].values()) / len(truth)
        labels[name + "/truth"] = truth
    everything = [(labels[c + "/truth"][t], labels[c][t]) for c in judge.CONFIGS for t in labels[c]]
    report["all"] = judge.agreement([t for t, _ in everything], [x for _, x in everything])
    report["gate_with_one_run_per_task"] = {}
    for name in judge.CONFIGS[1:]:
        row = {}
        for scorer, suffix in (("rules", "/truth"), ("judge", "")):
            before, after = labels["baseline" + suffix], labels[name + suffix]
            diffs = np.array([(after[t] is True) - (before[t] is True) for t in sorted(before)])
            row[scorer] = decide(diffs, 1, ALLOWED_DROP)
        report["gate_with_one_run_per_task"][name] = row
    return report


def label_sample(replays, suite):
    """Runs for a person to label. The rule result and the judge's answer are left out on purpose."""
    rng = np.random.default_rng(11)
    pool = [(name, e) for name in judge.CONFIGS for e in replays[name]["episodes"] if e["repeat"] == 0]
    good = [i for i, (_, e) in enumerate(pool) if e["passed"]]
    bad = [i for i, (_, e) in enumerate(pool) if not e["passed"]]
    half = LABEL_SAMPLE // 2
    chosen = rng.permutation([*rng.choice(good, half, replace=False), *rng.choice(bad, half, replace=False)])
    return [
        {
            "config": name, "task": e["task"], "repeat": e["repeat"],
            "question": suite[e["task"]]["question"], "trace": e["trace"],
        }
        for name, e in (pool[i] for i in chosen)
    ]


def noise_report(run, splits=4000, seed=17):
    """False alarms on the real model: split 12 runs of one agent into two agents of 3 runs each, at random.

    The splits reuse the same runs, so their share is an estimate with a wide spread. To see how wide,
    the same is done after shuffling each task's 12 results, which makes the repeats independent.
    """
    ids = sorted({e["task"] for e in run["episodes"]})
    passed = np.zeros((len(ids), run["repeats"]), int)
    for e in run["episodes"]:
        passed[ids.index(e["task"]), e["repeat"]] = e["passed"]
    rng = np.random.default_rng(seed)
    shares = _split_verdicts(passed, splits, rng)

    spread = passed.sum(axis=0).var(ddof=1)
    shuffled = [rng.permuted(passed, axis=1) for _ in range(2000)]
    shuffled_spread = np.array([s.sum(axis=0).var(ddof=1) for s in shuffled])
    shuffled_fails = np.array([_split_verdicts(s, 200, rng)["fail"] for s in shuffled[:200]])
    rate = passed.mean(axis=1)
    return {
        "source": "recorded", "split": run["split"], "tasks": len(ids), "runs_per_task": run["repeats"],
        "allowed_drop": ALLOWED_DROP, "random_splits": splits,
        "verdict_share": shares,
        "passes_in_each_repeat": passed.sum(axis=0).tolist(),
        "tasks_with_mixed_results": int(((rate > 0) & (rate < 1)).sum()),
        "spread_between_repeats": float(spread),
        "if_repeats_were_independent": {
            "fail_share": float(shuffled_fails.mean()),
            "chance_of_a_fail_share_this_high": float((shuffled_fails >= shares["fail"]).mean()),
            "spread_between_repeats": float(shuffled_spread.mean()),
            "chance_of_a_spread_this_high": float((shuffled_spread >= spread).mean()),
        },
        "recording": run["recording"],
    }


def _split_verdicts(passed, splits, rng):
    """Share of each verdict when random groups of 3 repeats play the two agents."""
    half = runs.REPEATS
    counts = {"pass": 0, "fail": 0, "not enough evidence": 0}
    for _ in range(splits):
        order = rng.permutation(passed.shape[1])
        diffs = passed[:, order[:half]].sum(axis=1) - passed[:, order[half : 2 * half]].sum(axis=1)
        counts[decide(diffs, half, ALLOWED_DROP)["verdict"]] += 1
    return {verdict: count / splits for verdict, count in counts.items()}


def build_results():
    """Everything that follows from the recordings. Takes no model and no network."""
    configs = {name: c for name, c in load_configs().items() if c["kind"] != "noise"}
    suite = {t["id"]: t for t in tasks.load(SPLIT)[1]}
    replays = {name: runs.replay(SPLIT, name) for name in configs}
    baseline = replays["baseline"]
    repeats = baseline["repeats"]
    baseline_passes = [sum(row["before"]) for row in flipped_traces(baseline, baseline, suite)]

    table, page = {}, {}
    for name, config in configs.items():
        table[name] = {k: config[k] for k in ("label", "kind", "about")} | summary(replays[name])
        table[name]["recording"] = replays[name]["recording"]
        if name == "baseline":
            continue
        ids, diffs = pair(baseline, replays[name])
        table[name]["gate"] = compare(baseline, replays[name], ALLOWED_DROP)
        table[name]["failed_by_smaller_suites"] = catch_rates(diffs, repeats)
        table[name]["tokens_change"] = cost_change(
            baseline, replays[name], lambda e: e["prompt_tokens"] + e["completion_tokens"]
        )
        table[name]["model_seconds_change"] = cost_change(baseline, replays[name], lambda e: e["model_ms"] / 1000)
        page[name] = {
            "verdicts": smaller_suites(ids, diffs, repeats),
            "tasks": flipped_traces(baseline, replays[name], suite),
        }

    detectable = [
        {
            "tasks": size, "repeats": repeats, "allowed_drop": drop,
            "smallest_detectable_points": simulate.smallest_detectable_drop(baseline_passes, repeats, size, drop),
            "unchanged": simulate.verdict_chances(baseline_passes, repeats, size, 0, drop, 2000, 13),
        }
        for size in SIZES for drop in DROPS
    ]

    write(RESULTS / "heldout.json", {
        "tasks_version": tasks.fingerprint(), "split": SPLIT, "tasks": len(suite), "repeats": repeats,
        "allowed_drop": ALLOWED_DROP, "source": "recorded", "configs": table, "detectable": detectable,
    })
    write(RESULTS / "noise.json", noise_report(runs.replay("dev", "noise-check")))
    write(RESULTS / "judge.json", judge_report(replays, suite))
    write(PAGE_DATA / "summary.json", {
        "tasks": len(suite), "repeats": repeats, "allowed_drop": ALLOWED_DROP, "sizes": SIZES, "drops": DROPS,
        "detectable": detectable, "configs": table,
    })
    for name, data in page.items():
        write(PAGE_DATA / f"{name}.json", data, indent=None)
    write(PAGE_DATA / "label-sample.json", label_sample(replays, suite), indent=None)


def environment():
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return {
        "date": datetime.date.today().isoformat(), "commit": commit.stdout.strip(),
        "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} cores",
        "python": platform.python_version(), "numpy": np.__version__,
        "load_average": round(os.getloadavg()[0], 1),
    }


def build_simulation(trials=4000):
    """Check the gate against known truth. The truth is invented, so this says nothing about the agent."""
    rows = [
        simulate.check_gate(scenario, size, repeats, ALLOWED_DROP, trials, seed=100 + size + repeats)
        for scenario in simulate.SCENARIOS
        for repeats in (1, runs.REPEATS)
        for size in SIZES
    ]
    about = {"source": "simulated", "trials_per_row": trials, "environment": environment()}
    write(RESULTS / "simulation.json", {**about, "rows": rows})
