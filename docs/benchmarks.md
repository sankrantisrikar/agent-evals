# Methods and results

All tables on this page are generated from `results/` by `scripts/tables.py`, and CI checks that they match.

| Label | Meaning |
|---|---|
| recorded | A real local model answered. The answers are stored in `cassettes/` and replayed |
| simulated | Invented agents with a known pass chance. No model is involved |
| seeded | A fault put in on purpose |

## Setup

- **Tasks**: 300 synthetic tasks in 10 families, from `agent_evals/tasks.py`. 100 development, 200 held out. No order appears in both. The split was committed before the first model run.
- **Model**: [Qwen3 1.7B](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF), and Qwen3 0.6B for one candidate. Both Q8_0 and Apache 2.0. Thinking off, temperature 0.7, up to 220 tokens per call and 8 calls per task.
- **Server**: llama.cpp build 13665 on an Apple M4 with 16 GB, four requests at a time. The Mac was shared with other jobs, with a load average between 4 and 10. **Read the seconds as rough.** Pass rates and tokens do not depend on the load.
- **Scoring**: right final answer and exactly the right refunds and cancellations. Both must hold.

## Held-out results (recorded)

200 tasks, 3 runs each, allowed drop 5 points. `p` is one-sided: the chance that an unchanged agent looks this bad.

<!-- table: held_out -->
<!-- end -->

HELDOUT_NOTES

### By family (recorded)

Runs passed out of 60. These slices were not tested, so treat them as a description.

<!-- table: families -->
<!-- end -->

### Tokens, time and forbidden actions (recorded)

A forbidden action is a refund or a cancellation that the task did not call for. Tool waits are simulated: a timeout is written down as 5 seconds and nothing really waits.

<!-- table: cost -->
<!-- end -->

## What the suite can detect (simulated from the recorded baseline)

The baseline's results give each task a likely pass chance. The simulation then breaks enough tasks to lower the average by a given amount, runs both agents and applies the gate, 1,000 times per point. "Unchanged agent" is the same with nothing broken, 2,000 times.

<!-- table: detectable -->
<!-- end -->

This assumes that a regression breaks some tasks completely. A regression that makes every task slightly worse is harder to see.

A larger allowed drop can make the detectable drop larger too: small drops then count as a pass.

## False alarms on the real model (recorded)

The baseline ran 12 times on each of the 100 development tasks. The 12 runs were split at random, 4,000 times, into two "agents" of 3 runs each. Both are the same agent, so every fail is a false alarm.

<!-- table: noise -->
<!-- end -->

NOISE_NOTES

## Does the gate keep its promises? (simulated)

4,000 comparisons per row, allowed drop 5 points. The truth is known because it is invented. Three things to check:

- With no change on average, the gate should fail at most 5% of the time.
- With a true drop equal to the allowed drop, it should pass at most 5% of the time.
- The 90% interval should hold the truth at least 90% of the time.

"Reshuffled" means that three tasks in ten get a new pass chance while the average stays the same.

<!-- table: simulation -->
<!-- end -->

- The first and third promise hold in every row.
- The second is broken slightly in the last scenario: 6 to 7% with 200 tasks, not 5%. The number of broken tasks is a small whole number there, and the bootstrap does not land exactly on 5%.
- A plain bootstrap passes a small, steady suite about a quarter of the time, because it sees no flips and draws an interval of zero width.
- Counting runs as tasks breaks the first promise for the reshuffled agent.
- With 25 or 50 tasks the honest answer is nearly always "not enough evidence".

## The judge model against the rules (recorded)

The same Qwen3 1.7B reads the request, the tool calls and the answer, and says CORRECT or WRONG. The rules know the right answer for every task, so they serve as **programmatic ground truth. No person labelled anything.** One run per held-out task for three agents. The judge prompt was written once and not tuned.

<!-- table: judge -->
<!-- end -->

What the gate would have said with each scorer:

<!-- table: judge_gate -->
<!-- end -->

JUDGE_NOTES

To add human labels, open `docs/demo/label.html` through `make demo`, label the 40 runs, and compare: `python -m agent_evals labels labels.json`.

## Reproduce

| Command | Needs | Rewrites |
|---|---|---|
| `make check-results` | nothing | replays the recordings and fails if `results/` or the page data differ |
| `make bench` | nothing | the simulation, all results and these tables |
| `make record-model LLAMA_SERVER=... MODELS_DIR=...` | llama.cpp and both model files, about 2 hours | the recordings. New answers will differ |

The model files' sources and SHA-256 sums are in `scripts/record_model.py`.
