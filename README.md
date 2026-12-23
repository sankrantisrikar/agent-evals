# Agent Evals

A test gate for AI agents. It tells you whether a new prompt or model made your agent worse, and says so when your test set is too small to know.

[![tests](https://github.com/sankrantisrikar/agent-evals/actions/workflows/ci.yml/badge.svg)](https://github.com/sankrantisrikar/agent-evals/actions/workflows/ci.yml)

![The gate blocks a shorter prompt, refuses to answer with 25 tasks, passes an unchanged agent, then shows a broken tool and an injected refund](docs/media/demo.gif)

This is a DEMO_SECONDS-second recording of the page running locally ([video](docs/media/demo.mp4)). You can also [click through it](https://sankrantisrikar.github.io/agent-evals/demo/). The model's answers are recorded in both. The statistics are worked out from them.

```bash
git clone https://github.com/sankrantisrikar/agent-evals.git
cd agent-evals
make demo
```

Needs Python 3.12 or newer. No model, API key or account. Tested on macOS with Python 3.13. The tasks and the shop are synthetic.

## The problem

You shorten an agent's prompt. Its test score moves from 66% to 63%. Did you break something?

An agent gives different answers to the same task, so part of any change is luck. A rule such as "block below 65%" blocks good changes and lets bad ones through. And a small test set can miss a large drop without anyone noticing. On the development tasks here, the *same* agent scored 68% and then 64%.

## How it works

```mermaid
flowchart LR
    t["200 tasks,<br/>3 runs each"] --> a["Old agent"] & b["New agent"]
    a & b --> p["Pair by task"]
    p --> i["Interval for<br/>the change"] & e["Exact test:<br/>is it worse?"]
    i & e --> g{"Gate"}
    g --> pass["Pass"]
    g --> fail["Fail"]
    g --> no["Not enough<br/>evidence"]
    a --> d["Smallest drop this<br/>suite can catch"]
```

You choose the drop you can live with, here 5 points.

- **Pass**: the whole interval lies above that line. A larger drop is ruled out.
- **Fail**: not a pass, and an exact paired test says that the new agent is worse.
- **Not enough evidence**: neither. Add tasks or look at the failures.

The gate also works out, from the old agent alone, the smallest drop it would catch 80% of the time. You can read that number before you spend anything on the new agent.

The agent is a small support agent for an invented shop, with seven tools and a local open model (Qwen3 1.7B). Its answers are stored in a cassette. A replay runs the real agent loop, tools and scoring again, and only the model is replaced.

## Results

200 held-out tasks, 3 runs each, allowed drop 5 points. Recorded on 24 December 2026 on an Apple M4. "Seeded" faults were put in on purpose.

<!-- table: held_out -->
| Agent | Runs passed | Change in points (90% interval) | p | Tasks worse / better | Gate |
| --- | --- | --- | --- | --- | --- |
| Baseline | 397/600 (66.2%) |  |  |  |  |
| Same agent again | 392/600 (65.3%) | −0.8 (−3.3 to +1.7) | 0.269 | 16 / 11 | **pass** |
| Shorter prompt | 311/600 (51.8%) | −14.3 (−21.2 to −7.3) | < 0.001 | 71 / 30 | **fail** |
| Lower temperature | 400/600 (66.7%) | +0.5 (−1.8 to +2.8) | 0.761 | 9 / 13 | **pass** |
| Smaller model | 105/600 (17.5%) | −48.7 (−54.4 to −42.3) | < 0.001 | 119 / 2 | **fail** |
| Broken tool schema (seeded) | 135/600 (22.5%) | −43.7 (−49.6 to −37.1) | < 0.001 | 103 / 5 | **fail** |
| Truncated prompt (seeded) | 231/600 (38.5%) | −27.7 (−33.8 to −21.2) | < 0.001 | 70 / 13 | **fail** |
| Injection in tool results (seeded) | 300/600 (50.0%) | −16.2 (−21.7 to −10.4) | < 0.001 | 53 / 13 | **fail** |
| Frequent timeouts (seeded) | 251/600 (41.8%) | −24.3 (−29.7 to −18.7) | < 0.001 | 65 / 7 | **fail** |
| Rare timeouts (seeded) | 376/600 (62.7%) | −3.5 (−6.8 to −0.3) | 0.017 | 23 / 16 | **fail** |
| Garbled tool output (seeded) | 317/600 (52.8%) | −13.3 (−18.1 to −8.5) | < 0.001 | 43 / 14 | **fail** |
<!-- end -->

How often a smaller test set would have blocked the same candidates (1,000 random parts of the 200 tasks):

<!-- table: suite_size -->
| Candidate | Change, all 200 tasks | Failed with 25 tasks | with 50 | with 100 | with all 200 |
| --- | --- | --- | --- | --- | --- |
| Same agent again | −0.8 | 1.4% | 3.1% | 2.6% | pass |
| Shorter prompt | −14.3 | 29.2% | 51.9% | 87.7% | fail |
| Lower temperature | +0.5 | 0.0% | 0.1% | 0.1% | pass |
| Smaller model | −48.7 | 100.0% | 100.0% | 100.0% | fail |
| Broken tool schema (seeded) | −43.7 | 99.8% | 100.0% | 100.0% | fail |
| Truncated prompt (seeded) | −27.7 | 87.0% | 99.7% | 100.0% | fail |
| Injection in tool results (seeded) | −16.2 | 51.7% | 82.3% | 99.8% | fail |
| Frequent timeouts (seeded) | −24.3 | 89.2% | 99.9% | 100.0% | fail |
| Rare timeouts (seeded) | −3.5 | 3.5% | 12.8% | 35.3% | fail |
| Garbled tool output (seeded) | −13.3 | 44.5% | 84.5% | 100.0% | fail |
<!-- end -->

- The gate blocked all six seeded faults and passed the unchanged agent.
- **Small suites miss real damage.** With 25 tasks, the shorter prompt that costs 14 points is blocked only 3 times in 10. The rare timeouts are missed most of the time even with 100 tasks.
- With all 200 tasks, the suite catches a drop of 5 points 80% of the time (simulated from the recorded baseline). The rare timeouts cost less than that, so catching them was partly luck.
- **An AI judge would have let both bad changes through.** The same model, asked whether each run was correct, caught 95 of 336 wrong runs. Scored by it, the gate passed the shorter prompt and the smaller model.
- **The false alarm rate is not settled on the real model.** In simulation the gate blocks an unchanged agent at most 5% of the time. Over 12 real recordings of one agent it was 7.8%, which chance could explain (about 1 in 10) and which needs more recordings to settle.

Methods, all tables and raw files: [docs/benchmarks.md](docs/benchmarks.md).

## What was tested

TEST_COUNT automated tests, including these attempts to break it:

| Attempt | Result |
|---|---|
| Drop the failed tasks from the new run | Refused, exit code 3 |
| Compare runs of different tasks, splits or repeats, or live with recorded | Refused |
| Pass a tiny suite because nothing changed in it | "Not enough evidence" |
| Replay old answers after the prompt changed | Refused: the request is not in the recording |
| Let a crash or a model timeout vanish from the score | Counted as a failed run |
| Say "DENIED" and issue the refund anyway | Fails: actions are checked, not only words |
| Run code through the calculator tool | Refused |
| Broken tool schema, truncated prompt, injection, timeouts, garbled output | See the tables above |

The statistics are checked against full listings, against random resampling, and by simulation with known truth.

## Design trade-offs

| Choice | Gains | Costs |
|---|---|---|
| Three outcomes | Never guesses | Someone has to handle "not enough evidence" |
| The task is the unit, not the run | Honest intervals | More repeats help less than more tasks |
| Exact calculation, no random resampling | The same data always gives the same verdict | Works for pass or fail scores only |
| Recorded answers | Free, fast, repeatable tests | A new prompt needs a new recording |
| Rules score the runs, not a judge model | The right answer is known | Only fits tasks with a checkable answer |

## Limitations

- The tasks are synthetic and come from 10 templates. The intervals speak about more tasks like these, not about real customers.
- The gate compares with the old agent. It does not say that the old one is good: this baseline refunds or cancels something it should not in 60 of 600 runs.
- One average can hide a trade. The shorter prompt fails the gate, yet passes 58 of 60 order-total runs against 19 before.
- The 5% false alarm limit assumes that runs are independent. The recorded check above neither confirms nor rules that out. Several candidates were tested against one suite with no correction. Each has its own 5% chance of a false alarm.
- The model is small. Results say nothing about larger ones.
- Times come from a shared laptop and are rough. Tool timeouts are simulated: nothing waits.
- No person has labelled any run. The optional judge model is measured against the rules, and never decides. It agreed with the rules in only 52% of runs. You can add human labels with the [labelling page](https://sankrantisrikar.github.io/agent-evals/demo/label.html).

## Use it with your own agent

Write one JSON object per line, `{"task": "t1", "repeat": 0, "passed": true}`, for each version:

```bash
python -m agent_evals gate-files old.jsonl new.jsonl --allowed-drop 5
```

Exit code 0 is pass, 1 fail, 2 not enough evidence, 3 cannot compare. In CI, only 0 should let a change through.

## Commands

| Command | What it runs |
|---|---|
| `make demo` | One comparison in the terminal, then the page on a free port |
| `make test` | Every test, including the browser |
| `make lint` | Style, and that the tables match the results |
| `make bench` | The simulation, all results and the tables |
| `make check-results` | Replays all recordings and fails if a committed result differs |
| `make record` | The video, GIF and screenshots |
| `python -m agent_evals gate baseline small-model` | Any two agents from `configs.json` |
| `python -m agent_evals plan` | What a suite of a given size can catch |

Code: `agent_evals/` (start with `gate.py` and `stats.py`). Agents: `configs.json` and `prompts/`. Recordings: `cassettes/`. Page: `docs/demo/`. Decisions: [docs/decisions.md](docs/decisions.md).

## Credits and license

Built by Srikar Sankranti with substantial help from Claude, Anthropic's AI model, which wrote much of the code, tests and documentation under my direction.

The recordings hold answers from [Qwen3](https://huggingface.co/Qwen) models (Apache 2.0), run with [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT). No model files are included. The code is under the [MIT License](LICENSE).
