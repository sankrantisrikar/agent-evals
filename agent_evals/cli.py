"""Command line: python -m agent_evals <command>. The gate's exit code is its verdict."""

import argparse
import json
import sys
from pathlib import Path

from agent_evals import runs, simulate
from agent_evals.gate import EXIT_CODES, NotComparable, compare, pass_counts
from agent_evals.judge import agreement, ask_judge
from agent_evals.labels import LabelError, load_labels
from agent_evals.model import Cassette, CassetteError, CassetteMiss
from agent_evals.tasks import load

UNUSABLE = 3


def percent(text):
    value = float(text)
    if not 0 <= value < 100:
        raise argparse.ArgumentTypeError("must be at least 0 and below 100")
    return value


def points(fraction):
    return f"{100 * fraction:+.1f}"


def show(result, baseline, candidate):
    print(f"{candidate} against {baseline}: {result['tasks']} tasks, {result['repeats']} runs each")
    print(f"  change      {points(result['change'])} points, "
          f"90% interval {points(result['low'])} to {points(result['high'])}")  # fmt: skip
    print(f"  gate line   {points(-result['allowed_drop'])} points")
    print(f"  tasks       {result['worse_tasks']} worse, {result['better_tasks']} better")
    print(f"  exact test  p = {result['p_worse']:.4f}, the chance that an unchanged agent looks this bad")
    print(f"  verdict     {result['verdict'].upper()}")


def show_power(passes, repeats, tasks, allowed_drop):
    smallest = simulate.smallest_detectable_drop(passes, repeats, tasks, allowed_drop)
    unchanged = simulate.verdict_chances(passes, repeats, tasks, 0, allowed_drop, 1000, 13)
    found = f"{smallest} points" if smallest else "none: no drop is found 80% of the time"
    print(f"  {tasks:>4} tasks: smallest drop found 80% of the time: {found}; "
          f"an unchanged agent passes {100 * unchanged['pass']:.0f}% of the time")  # fmt: skip
    return smallest


def read_run(path):
    """A run from another harness: one JSON object per line with task, repeat and passed."""
    episodes = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    for e in episodes:
        if not isinstance(e.get("passed"), bool):
            raise NotComparable(f"{path}: 'passed' must be true or false in {e}")
        e.setdefault("repeat", 0)
    repeats = 1 + max((e["repeat"] for e in episodes), default=0)
    return {"config": str(path), "split": "file", "tasks_version": "file", "source": "file",
            "repeats": repeats, "episodes": episodes}  # fmt: skip


def gate(baseline, candidate, args):
    result = compare(baseline, candidate, args.allowed_drop / 100)
    show(result, baseline["config"], candidate["config"])
    print("What this suite can find, from the baseline alone (simulated):")
    show_power(list(pass_counts(baseline).values()), baseline["repeats"], result["tasks"], args.allowed_drop / 100)
    return EXIT_CODES[result["verdict"]]


def compare_labels(args):
    """Agreement of a person's labels with the rules and with the judge."""
    people = load_labels(args.file)
    suite = {t["id"]: t for t in load(args.split)[1]}
    model = Cassette(runs.cassette_path(args.split, "judge"))
    episodes = {}
    for config in {key[0] for key in people}:
        for e in runs.replay(args.split, config)["episodes"]:
            episodes[config, e["task"], e["repeat"]] = e
    keys = [k for k, label in people.items() if label is not None]
    if not keys:
        raise LabelError("every label is 'unsure'")
    unknown = [k for k in keys if k not in episodes]
    if unknown:
        raise LabelError(f"no recorded run for {unknown[0]}")
    human = [people[k] for k in keys]
    print("rules against the person:", agreement(human, [episodes[k]["passed"] for k in keys]))
    judged = [ask_judge(suite[k[1]], episodes[k], model) for k in keys]
    print("judge against the person:", agreement(human, judged))
    return 0


def parse(argv):
    parser = argparse.ArgumentParser(prog="agent_evals", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    one = commands.add_parser("gate", help="compare two recorded configurations")
    one.add_argument("baseline")
    one.add_argument("candidate")
    two = commands.add_parser("gate-files", help="compare two result files from another harness")
    two.add_argument("baseline", type=Path)
    two.add_argument("candidate", type=Path)
    for command in (one, two):
        command.add_argument("--allowed-drop", type=percent, default=5, help="in points, default 5")
    plan = commands.add_parser("plan", help="what a suite can detect, before running a candidate")
    plan.add_argument("--baseline", default="baseline")
    plan.add_argument("--allowed-drop", type=percent, default=5)
    plan.add_argument("--tasks", type=int, nargs="+", default=[25, 50, 100, 200, 400])
    labels = commands.add_parser("labels", help="compare a person's labels with the rules and the judge")
    labels.add_argument("file", type=Path)
    for command in (one, plan, labels):
        command.add_argument("--split", choices=("dev", "heldout"), default="heldout")
    commands.add_parser("results", help="replay the recordings and rewrite results/ and the page data")
    commands.add_parser("simulate", help="check the gate against known truth and rewrite results/simulation.json")
    return parser.parse_args(argv)


def run(args):
    if args.command == "gate":
        return gate(runs.replay(args.split, args.baseline), runs.replay(args.split, args.candidate), args)
    if args.command == "gate-files":
        return gate(read_run(args.baseline), read_run(args.candidate), args)
    if args.command == "plan":
        baseline = runs.replay(args.split, args.baseline)
        passes = list(pass_counts(baseline).values())
        print(f"From {len(passes)} recorded tasks, {baseline['repeats']} runs each (simulated):")
        for tasks in args.tasks:
            show_power(passes, baseline["repeats"], tasks, args.allowed_drop / 100)
        return 0
    if args.command == "labels":
        return compare_labels(args)
    from agent_evals import report

    report.build_results() if args.command == "results" else report.build_simulation()
    return 0


def main(argv=None):
    try:
        args = parse(argv)
    except SystemExit as stop:
        # argparse exits with 2, which here means "not enough evidence".
        return UNUSABLE if stop.code else 0
    try:
        return run(args)
    except (NotComparable, CassetteError, CassetteMiss, LabelError, OSError, ValueError, KeyError) as error:
        print(f"cannot compare: {error}", file=sys.stderr)
        return UNUSABLE
