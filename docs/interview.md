# Interview notes

## The idea in one minute

An agent gives different answers to the same task. So when its score moves after a change, part of the move is luck. This gate runs the old and the new version on the same tasks, compares them task by task, and gives one of three answers. "Not enough evidence" is the important one: it stops a small test set from pretending to know. The same maths, run on the old version alone, says how small a drop the suite could ever catch.

## Critical code paths

1. `agent_evals/agent.py`, `run_episode`: the loop. Model call, tool calls, results back into the history, stop at an answer or after 8 calls.
2. `agent_evals/model.py`, `Cassette.ask`: the request is hashed and looked up. A miss is an error, never a live call.
3. `agent_evals/gate.py`, `pair`: refuses runs that do not match, before any statistics.
4. `agent_evals/stats.py`, `bootstrap_interval` and `sign_flip_p`: the two exact calculations.
5. `agent_evals/gate.py`, `decide`: the rule itself, ten lines.
6. `agent_evals/simulate.py`, `check_gate` and `smallest_detectable_drop`: checks against known truth, and the planning number.

Follow one comparison: `python -m agent_evals gate baseline short-prompt`.

## Likely questions

**Why pair by task?** Tasks differ in difficulty far more than versions do. Pairing removes that difference. Only tasks whose result changed carry information.

**Why not count 3 runs of 200 tasks as 600 samples?** The question is how the agent does on new tasks of this kind. Three runs of one task share that task's difficulty and its reaction to the change. In simulation, counting runs as tasks raised false alarms above the 5% limit when a change helped some tasks and hurt others.

**How can a bootstrap be exact?** With 3 runs, a task's difference is one of 7 whole numbers. The sum of 200 draws from those has a distribution that can be computed by convolution. Random resampling only estimates it. The test suite checks both against each other, and against a full listing for a tiny suite.

**Why does the lower end assume one more loss than was seen?** Ten tasks with no change give a plain bootstrap interval from 0 to 0, which passes anything. Not having seen a loss in ten tasks does not show there are none.

**Why two rules, an interval and a test?** They answer different questions. Pass needs proof that the drop is small enough. Fail needs proof that there is a drop. Lack of proof for one is not proof of the other.

**What if the candidate crashes on some tasks?** A crash is a failed run. A missing run stops the comparison with exit code 3.

**Can the judge model decide?** No. It is measured against rules that know the right answers. It caught 95 of 336 wrong runs, and with its scores the gate would have passed two real regressions.

**What would you change for a real product?** Tasks sampled from real traffic, a second gate for forbidden actions, and correction for testing many candidates against one suite.

## Three questions to answer without help

1. The same agent, run twice, was failed by the gate on the development split. Is the gate broken? How would you find out?
2. You may pay for 600 runs. Would you take 600 tasks once, 200 tasks 3 times, or 60 tasks 10 times? Why?
3. Thirty teams use this gate every day. How many good changes does it block in a month, and what would you do about it?

## Resume bullets

- Built a regression gate for AI agents with pass, fail and "not enough evidence" outcomes, using exact paired bootstrap intervals and a sign-flip test. On 200 held-out tasks it blocked all six seeded faults and passed an unchanged agent, with false alarms at or below 5% in simulation.
- Showed that test-set size decides what a gate can see: 25 tasks blocked a prompt change that cost 14 points only 29% of the time, against a fail with 200 tasks. Also measured an LLM judge that caught 28% of wrong runs and would have let the change through.
