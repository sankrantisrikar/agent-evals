"""The gate rule, the checks that stop an unfair comparison, and its error rates by simulation."""

import json

import numpy as np
import pytest

from agent_evals import cli, simulate
from agent_evals.gate import FAIL, PASS, UNSURE, NotComparable, compare, decide


def make_run(passes, repeats=1, name="run", **changes):
    """A run in which task i passes its first passes[i] repeats."""
    episodes = [
        {"task": f"t{i:03d}", "repeat": r, "passed": r < count}
        for i, count in enumerate(passes)
        for r in range(repeats)
    ]
    run = {"config": name, "split": "x", "tasks_version": "v", "source": "recorded", "repeats": repeats}
    return {**run, "episodes": episodes, **changes}


def test_three_outcomes():
    assert decide([0] * 200, 1, 0.05)["verdict"] == PASS
    assert decide([-1] * 30 + [0] * 170, 1, 0.05)["verdict"] == FAIL
    assert decide([-1] * 12 + [1] * 10 + [0] * 178, 1, 0.05)["verdict"] == UNSURE


def test_no_flips_on_a_tiny_suite_is_not_a_pass():
    assert decide([0] * 10, 3, 0.05)["verdict"] == UNSURE


def test_an_improvement_passes():
    assert decide([1] * 20 + [0] * 80, 1, 0.05)["verdict"] == PASS


def test_a_drop_that_is_real_but_inside_the_limit_passes():
    result = decide([-1] * 10 + [0] * 990, 1, 0.05)
    assert result["p_worse"] < 0.05 and result["verdict"] == PASS


def test_order_of_results_does_not_matter():
    a, b = make_run([1, 0, 1, 1]), make_run([0, 1, 1, 0])
    b["episodes"].reverse()
    assert compare(a, b, 0.05)["change"] == -0.25


def test_dropping_failed_tasks_is_refused():
    with pytest.raises(NotComparable, match="missing 1 tasks"):
        compare(make_run([1, 1, 0]), make_run([1, 1]), 0.05)


@pytest.mark.parametrize(
    "changes", [{"tasks_version": "w"}, {"split": "dev"}, {"source": "live"}, {"repeats": 2}, {"episodes": []}]
)
def test_unlike_runs_are_refused(changes):
    with pytest.raises(NotComparable):
        compare(make_run([1, 1]), make_run([1, 1], **changes), 0.05)


def test_lost_and_duplicated_repeats_are_refused():
    whole, lost, doubled = make_run([2, 1], 2), make_run([2, 1], 2), make_run([2, 1], 2)
    lost["episodes"].pop()
    doubled["episodes"].append(doubled["episodes"][0])
    for broken in (lost, doubled):
        with pytest.raises(NotComparable):
            compare(whole, broken, 0.05)


TRIALS = 1500
SLACK = 0.018  # about three standard errors of a 5% rate over 1,500 trials


@pytest.mark.parametrize("repeats", [1, 3])
@pytest.mark.parametrize("tasks", [30, 200])
def test_simulated_error_rates(tasks, repeats):
    def rates(scenario):
        return simulate.check_gate(scenario, tasks, repeats, 0.05, TRIALS, seed=tasks + repeats)

    for scenario in ("no change", "reshuffled"):
        assert rates(scenario)["fail"] <= 0.05 + SLACK
    for scenario in ("drop equal to the allowed drop", "same, for an agent with no randomness"):
        row = rates(scenario)
        assert row["pass"] <= 0.05 + SLACK
        assert row["covered"] >= 0.90 - SLACK * 1.5


def test_counting_runs_as_tasks_raises_false_alarms():
    row = simulate.check_gate("reshuffled", 200, 3, 0.05, TRIALS, seed=2)
    assert row["naive_fail"] > 0.07 > row["fail"]


def test_plain_bootstrap_passes_a_small_steady_suite_too_often():
    row = simulate.check_gate("same, for an agent with no randomness", 25, 3, 0.05, TRIALS, seed=2)
    assert row["plain_pass"] > 0.2 and row["pass"] == 0


def test_smallest_detectable_drop_shrinks_with_more_tasks():
    passes = [3] * 60 + [2] * 15 + [1] * 10 + [0] * 15
    small, large = (simulate.smallest_detectable_drop(passes, 3, n, 0.05, trials=300) for n in (50, 200))
    assert 0 < large < small
    chances = simulate.verdict_chances(passes, 3, 200, large / 100, 0.05, 1500, seed=99)
    assert chances["fail"] > 0.74


def test_pass_chances_recover_a_known_mix():
    rng = np.random.default_rng(4)
    a, b = simulate.fit_pass_chances(rng.binomial(3, rng.beta(2, 1, 20_000)), 3)
    assert a == pytest.approx(2, abs=0.15) and b == pytest.approx(1, abs=0.1)


def write_rows(path, passes):
    path.write_text("".join(json.dumps({"task": f"t{i}", "passed": p}) + "\n" for i, p in enumerate(passes)))
    return str(path)


def test_exit_codes_for_files_from_another_harness(tmp_path, capsys):
    good = write_rows(tmp_path / "good.jsonl", [True] * 100)
    bad = write_rows(tmp_path / "bad.jsonl", [True] * 70 + [False] * 30)
    small = write_rows(tmp_path / "small.jsonl", [True] * 99)
    assert cli.main(["gate-files", good, good]) == 0
    assert cli.main(["gate-files", good, bad]) == 1
    assert cli.main(["gate-files", good, bad, "--allowed-drop", "0"]) == 1
    assert cli.main(["gate-files", good, small]) == cli.UNUSABLE
    assert "missing 1 tasks" in capsys.readouterr().err
    assert cli.main(["gate-files", good, str(tmp_path / "none.jsonl")]) == cli.UNUSABLE
    assert cli.main(["gate-files", good, good, "--allowed-drop", "-1"]) == cli.UNUSABLE
    text = write_rows(tmp_path / "text.jsonl", ["no"])
    assert cli.main(["gate-files", text, text]) == cli.UNUSABLE
    few = write_rows(tmp_path / "few.jsonl", [True] * 10)
    assert cli.main(["gate-files", few, few]) == 2
