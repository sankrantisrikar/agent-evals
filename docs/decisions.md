# Design and decisions

Written before any code or model run. Later changes are added at the end, with the reason.

## The question

A team changes an agent's prompt or model. Its test suite score moves from 71% to 68%. Is that a regression, or the noise of a model that answers differently each time? Most evaluation tools print the two numbers and leave it there. A fixed "block below 70%" rule blocks good changes and lets bad ones through.

This project is a gate that answers with one of three words, and says before the run how small a drop the suite could see.

## The design

1. **Tasks.** 300 synthetic tasks for a shop's support agent, in 10 families, generated from a seed. Every task has a checkable answer and a list of the actions the agent should take. 100 are the development split, 200 are held out. The split is committed before the first model run.
2. **Tools.** Seven deterministic functions over a generated world. The same call always gives the same result.
3. **Agent.** A plain loop: ask the model, run the tool it asks for, repeat, up to 8 model calls.
4. **Cassette.** Each model request is hashed. The answer is stored under the hash. A replay runs the real agent loop, tools and scorers again, and only the model is replaced. A changed prompt changes the hash, so a stale answer cannot be used by accident.
5. **Scoring.** Rules only: right final answer and right actions. A judge model is optional and never feeds the gate.
6. **Gate.** Paired by task, three outcomes.

## The gate rule

For each task, `d` = candidate pass rate minus baseline pass rate over the repeats. The average of `d` is the estimated change. The *allowed drop* is set by the user.

- **Pass**: the lower end of the interval is above minus the allowed drop. A drop bigger than allowed is ruled out.
- **Fail**: not a pass, and the exact test says the candidate is worse (one-sided p ≤ 0.05).
- **Not enough evidence**: neither.

So the two ways to be wrong each have a stated limit: blocking an unchanged agent, and passing one that dropped by more than allowed. Simulation checks both.

## Decisions

| # | Decision | Reason |
|---|---|---|
| 1 | The task is the unit, not the run | Three runs of one task are not three tasks. Counting them as such makes intervals too narrow when a change helps some tasks and hurts others |
| 2 | The bootstrap distribution is computed exactly | `d` takes a handful of values, so the distribution of a resampled sum is a repeated convolution. No random resampling, so the same data always gives the same verdict |
| 3 | Each end of the interval assumes one more flipped task than was seen | With no flipped tasks a plain bootstrap gives an interval of zero width and would pass any candidate on a tiny suite |
| 4 | Exact sign-flip test on `d` | With one run per task it is exactly McNemar's exact test. With repeats it stays exact |
| 5 | Interval is 90% two-sided | Each end is then a one-sided 95% limit, which matches the test at 0.05 |
| 6 | Missing or extra tasks stop the comparison | An agent that crashes on hard tasks must not improve its score by losing them. A timeout or crash counts as a failed task |
| 7 | Recorded and live answers cannot be mixed | A run is either fully replayed or fully recorded, and carries that label |
| 8 | Qwen3 1.7B and 0.6B, Q8, through llama.cpp | Apache 2.0, 1.8 GB and 0.6 GB, support tool calls. Thinking is switched off to keep runs short |
| 9 | Temperature 0.7, seed from configuration, task, repeat and step | Real agents run with sampling. The configuration is in the seed so that two identical agents still differ, which gives a true no-change control |
| 10 | Python with NumPy only; plain HTML for the page | The statistics are the project. A framework would hide them |

## Plan for the runs

Fixed before the held-out split is touched: the tasks, the scorer, all configurations, the number of repeats and the allowed drop. The development split is for writing prompts and choosing those settings. The held-out split is run once per configuration.

Configurations: baseline; the same agent again (no-change control); a shorter prompt; a smaller model; and seeded faults: broken tool schema, truncated prompt, injection in tool results, tool timeouts (frequent and rare), garbled tool output.

## Out of scope

Hosted models, SWE-bench or other public scores, a general agent framework, human labels (a labelling page is provided, and no labels are shipped), dollar costs (the model is local, so tokens are reported).

## Changes made while building

- **Interval, before any model run.** The first version added one win and one loss to both ends. A simulated agent with no randomness and a true drop of 5 points on 100 tasks was then passed 13.7% of the time, against a limit of 5%: the added win pulled the lower end up. Now the lower end adds only a loss and the upper end only a win. See the last scenario in [benchmarks.md](benchmarks.md).
- **Prompts and tools, on the development split.** The first baseline prompt passed 54 of 100 development tasks and the revised one 65 of 100, one run each. The changes: tell the agent to call tools at once, explain which tool comes first, and remove an example sum from the calculator's description that the smaller model kept copying. The scorer now reads only the line that holds `ANSWER:`, because the agent often adds a sentence below it. The baseline still fails every shipping task: it quotes the weight of one unit. That was left alone. A suite with only solved tasks says little.
- **A lower temperature** was added as a third real change.

## Settings frozen before the held-out split was run

- 200 held-out tasks, 3 runs each, allowed drop 5 points, 90% interval, test at 0.05.
- Chosen from the development baseline: 100 tasks would find a 7 point drop 80% of the time, and 200 tasks a 5 point drop.
- Configurations as in `configs.json` at this commit. Each is run once.
- **The no-change control failed on the development split.** The same agent, run again with other seeds, passed 192 of 300 runs against 204, and the gate said fail (p = 0.010). The rule was not changed because of it. An unchanged agent should be blocked at most 5% of the time, so one case is possible but deserves a check. The baseline will be run 12 times per development task, and the runs split at random into pairs of identical agents, to count how often the gate raises a false alarm on the real model.

## After the held-out run

- **Nothing in the gate, scorer or configurations changed after the held-out split was run.** The page and the tables did.
- **The noise check did not clear the gate.** Real recordings gave 7.8% false alarms where independent runs would give about 3%, with a 1 in 10 chance of that by luck. The rule was left alone and the number is reported. A stricter test would hide it without explaining it.
- **The share of random smaller suites that block each candidate** was added to the results after seeing them. One smaller suite per size, as on the page, depends too much on which tasks it holds.
- **The judge stays out of the gate.** Its scores would have passed two real regressions.
