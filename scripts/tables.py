"""Write the tables in README.md and docs/benchmarks.md from results/. With --check, only compare."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
FILES = ("README.md", "docs/benchmarks.md")


def load(name):
    return json.loads((ROOT / "results" / f"{name}.json").read_text())


def table(head, rows):
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join("| " + " | ".join(str(c) for c in line) + " |" for line in lines)


def signed(value, digits=1):
    return f"{value:+.{digits}f}".replace("-", "−")


def share(value):
    return f"{100 * value:.1f}%"


def p_value(p):
    return "< 0.001" if p < 0.001 else f"{p:.3f}"


def between(low, high, digits=1):
    return f"{signed(low, digits)} to {signed(high, digits)}"


def held_out():
    rows = []
    for c in load("heldout")["configs"].values():
        name = c["label"] + (" (seeded)" if c["kind"] == "seeded" else "")
        passed = f"{c['passed']}/{c['runs']} ({share(c['pass_rate'])})"
        if "gate" not in c:
            rows.append([name, passed, "", "", "", ""])
            continue
        g = c["gate"]
        rows.append([name, passed, f"{signed(100 * g['change'])} ({between(100 * g['low'], 100 * g['high'])})",
                     p_value(g["p_worse"]), f"{g['worse_tasks']} / {g['better_tasks']}", f"**{g['verdict']}**"])
    return table(["Agent", "Runs passed", "Change in points (90% interval)", "p", "Tasks worse / better", "Gate"], rows)


def suite_size():
    rows = []
    for c in load("heldout")["configs"].values():
        if "gate" in c:
            name = c["label"] + (" (seeded)" if c["kind"] == "seeded" else "")
            rows.append([name, signed(100 * c["gate"]["change"]),
                         *(share(r) for r in c["failed_by_smaller_suites"].values()), c["gate"]["verdict"]])
    head = ["Candidate", "Change, all 200 tasks", "Failed with 25 tasks", "with 50", "with 100", "with all 200"]
    return table(head, rows)


def cost():
    rows = []
    for c in load("heldout")["configs"].values():
        row = [c["label"], f"{c['tokens_per_run']:,.0f}", "", f"{c['model_seconds_median']:.1f}",
               f"{c['model_seconds_p95']:.1f}", "", f"{c['simulated_tool_seconds_per_run']:.1f}",
               c["runs_with_unauthorised_action"]]
        if "gate" in c:
            for column, field, digits in ((2, "tokens_change", 0), (5, "model_seconds_change", 1)):
                change, low, high = c[field]
                row[column] = f"{signed(change, digits)} ({between(low, high, digits)})"
        rows.append(row)
    head = ["Agent", "Tokens per run", "Change (90% interval)", "Model seconds, median", "95th percentile",
            "Change in mean (90% interval)", "Tool wait per run, simulated s", "Runs with a forbidden action"]
    return table(head, rows)


def families():
    configs = load("heldout")["configs"]
    names = list(configs["baseline"]["families"])
    rows = [[n.replace("_", " "), *(configs[c]["families"][n][0] for c in configs)] for n in names]
    return table(["Family (60 runs each)", *(c["label"] for c in configs.values())], rows)


def detectable():
    rows = [
        [d["tasks"], f"{100 * d['allowed_drop']:.0f}", d["smallest_detectable_points"] or "none",
         share(d["unchanged"]["pass"]), share(d["unchanged"]["fail"])]
        for d in load("heldout")["detectable"]
    ]
    return table(["Tasks", "Allowed drop", "Smallest drop failed 80% of the time", "Unchanged agent passes",
                  "Unchanged agent fails"], rows)


def simulation():
    rows = [
        [r["scenario"], r["tasks"], r["repeats"], share(r["covered"]), share(r["fail"]), share(r["pass"]),
         share(r["naive_fail"]), share(r["plain_pass"])]
        for r in load("simulation")["rows"]
    ]
    head = ["Invented truth", "Tasks", "Runs", "Interval holds the truth", "Gate fails", "Gate passes",
            "Fails if runs count as tasks", "Passes with a plain bootstrap"]
    return table(head, rows)


def noise():
    n = load("noise")
    s, chance = n["verdict_share"], n["if_repeats_were_independent"]
    rows = [
        ["Recorded", share(s["pass"]), share(s["fail"]), share(s["not enough evidence"]),
         f"{n['spread_between_repeats']:.1f}"],
        ["Expected if repeats are independent", "", share(chance["fail_share"]), "",
         f"{chance['spread_between_repeats']:.1f}"],
        ["Chance of a value this high", "", share(chance["chance_of_a_fail_share_this_high"]), "",
         share(chance["chance_of_a_spread_this_high"])],
    ]
    return table(["", "Pass", "Fail (false alarm)", "Not enough evidence", "Variance of passes between repeats"], rows)


def judge():
    data = load("judge")
    rows = []
    for name, j in [*data["configs"].items(), ("all", data["all"])]:
        accepted, caught = j["correct_accepted_interval"], j["wrong_caught_interval"]
        rows.append([
            name, j["n"], share(j["agreement"]), f"{j['kappa']:.2f}",
            f"{j['correct_accepted']}/{j['reference_correct']} ({share(accepted[0])} to {share(accepted[1])})",
            f"{j['wrong_caught']}/{j['reference_wrong']} ({share(caught[0])} to {share(caught[1])})",
        ])
    return table(["Runs of", "Judged", "Agrees with the rules", "Kappa", "Correct runs accepted (95%)",
                  "Wrong runs caught (95%)"], rows)


def judge_gate():
    rows = []
    for name, row in load("judge")["gate_with_one_run_per_task"].items():
        for scorer, g in row.items():
            rows.append([name, scorer, f"{signed(100 * g['change'])} ({between(100 * g['low'], 100 * g['high'])})",
                         g["verdict"]])
    return table(["Candidate", "Scored by", "Change in points (90% interval)", "Gate, 1 run per task"], rows)


ALL = (held_out, suite_size, cost, families, detectable, simulation, noise, judge, judge_gate)
TABLES = {f.__name__: f for f in ALL}


def fill(text):
    def replace(match):
        return f"<!-- table: {match[1]} -->\n{TABLES[match[1]]()}\n<!-- end -->"

    return re.sub(r"<!-- table: (\w+) -->\n.*?<!-- end -->", replace, text, flags=re.DOTALL)


def main():
    stale = []
    for name in FILES:
        path = ROOT / name
        old = path.read_text()
        new = fill(old)
        if new != old:
            stale.append(name)
            if "--check" not in sys.argv:
                path.write_text(new)
    if stale and "--check" in sys.argv:
        sys.exit(f"tables do not match results/: {', '.join(stale)}. Run python scripts/tables.py")


if __name__ == "__main__":
    main()
