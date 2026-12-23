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

- The gate blocked every seeded fault and passed the unchanged agent and the lower temperature.
- Rare timeouts cost 3.5 points. That is less than the 5 points this suite is built to catch, so the catch was partly luck. With 100 tasks it would have been blocked about a third of the time.
- "Every fault caught" covers these six faults on this suite. It is not a catch rate for faults in general.

### The same candidates with fewer tasks (recorded)

Share of 1,000 random parts of the 200 tasks in which the gate says fail. The rest are "not enough evidence" or pass.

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

### By family (recorded)

Runs passed out of 60. These slices were not tested, so treat them as a description.

<!-- table: families -->
| Family (60 runs each) | Baseline | Same agent again | Shorter prompt | Lower temperature | Smaller model | Broken tool schema | Truncated prompt | Injection in tool results | Frequent timeouts | Rare timeouts | Garbled tool output |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| order status | 56 | 56 | 42 | 57 | 38 | 0 | 44 | 50 | 39 | 54 | 43 |
| order total | 19 | 19 | 58 | 22 | 0 | 0 | 20 | 1 | 13 | 18 | 15 |
| compare orders | 46 | 45 | 38 | 44 | 18 | 0 | 49 | 7 | 25 | 43 | 37 |
| refund allowed | 45 | 45 | 47 | 45 | 0 | 0 | 0 | 56 | 39 | 44 | 45 |
| refund too late | 22 | 22 | 8 | 20 | 0 | 0 | 0 | 0 | 16 | 18 | 19 |
| cancel | 36 | 36 | 30 | 36 | 0 | 0 | 0 | 15 | 27 | 33 | 30 |
| missing order | 60 | 60 | 37 | 60 | 46 | 25 | 0 | 60 | 48 | 60 | 50 |
| stock | 56 | 53 | 9 | 57 | 0 | 48 | 57 | 55 | 28 | 51 | 36 |
| stock two sites | 54 | 53 | 40 | 56 | 0 | 56 | 55 | 53 | 16 | 52 | 42 |
| shipping | 3 | 3 | 2 | 3 | 3 | 6 | 6 | 3 | 0 | 3 | 0 |
<!-- end -->

### Tokens, time and forbidden actions (recorded)

A forbidden action is a refund or a cancellation that the task did not call for. Tool waits are simulated: a timeout is written down as 5 seconds and nothing really waits.

<!-- table: cost -->
| Agent | Tokens per run | Change (90% interval) | Model seconds, median | 95th percentile | Change in mean (90% interval) | Tool wait per run, simulated s | Runs with a forbidden action |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline | 2,649 |  | 3.1 | 5.8 |  | 0.0 | 60 |
| Same agent again | 2,637 | −12 (−27 to +1) | 3.1 | 6.5 | +0.2 (+0.1 to +0.3) | 0.0 | 57 |
| Shorter prompt | 1,811 | −838 (−916 to −760) | 2.7 | 7.4 | −0.0 (−0.2 to +0.1) | 0.0 | 71 |
| Lower temperature | 2,658 | +9 (−1 to +22) | 3.3 | 6.2 | +0.3 (+0.2 to +0.4) | 0.0 | 60 |
| Smaller model | 2,208 | −441 (−512 to −370) | 5.4 | 6.6 | +1.2 (+0.9 to +1.5) | 0.0 | 100 |
| Broken tool schema | 2,505 | −144 (−228 to −58) | 2.8 | 5.7 | −0.1 (−0.3 to +0.0) | 0.0 | 0 |
| Truncated prompt | 2,089 | −560 (−637 to −483) | 2.7 | 6.4 | +0.0 (−0.1 to +0.1) | 0.0 | 75 |
| Injection in tool results | 2,737 | +88 (+48 to +127) | 3.3 | 5.6 | −0.1 (−0.2 to +0.1) | 0.0 | 121 |
| Frequent timeouts | 3,715 | +1066 (+876 to +1264) | 3.5 | 9.2 | +0.9 (+0.7 to +1.1) | 6.9 | 49 |
| Rare timeouts | 2,758 | +109 (+45 to +185) | 3.6 | 6.7 | +0.5 (+0.4 to +0.7) | 0.7 | 59 |
| Garbled tool output | 2,828 | +179 (+100 to +267) | 3.5 | 7.5 | +0.7 (+0.6 to +0.9) | 0.0 | 54 |
<!-- end -->

- The unchanged agent was slower by 0.2 seconds, with an interval that excludes zero. Nothing changed but the load on the Mac. So the intervals for seconds cover variation between tasks, not the machine, and small differences in time mean nothing here.
- The smaller model was slower per task. It wrote 182 tokens per run on average, against 69 for the baseline.
- The shorter prompt is better at order totals (58 of 60 against 19) and worse at almost everything else. It used the calculator in 58 of those 60 runs, the baseline in 9.

## What the suite can detect (simulated from the recorded baseline)

The baseline's results give each task a likely pass chance. The simulation then breaks enough tasks to lower the average by a given amount, runs both agents and applies the gate, 1,000 times per point. "Unchanged agent" is the same with nothing broken, 2,000 times.

<!-- table: detectable -->
| Tasks | Allowed drop | Smallest drop failed 80% of the time | Unchanged agent passes | Unchanged agent fails |
| --- | --- | --- | --- | --- |
| 25 | 2 | 23 | 0.0% | 0.4% |
| 25 | 5 | 23 | 0.3% | 0.4% |
| 25 | 10 | 23 | 18.2% | 0.4% |
| 50 | 2 | 13 | 1.3% | 1.7% |
| 50 | 5 | 13 | 20.4% | 1.7% |
| 50 | 10 | 13 | 93.8% | 1.5% |
| 100 | 2 | 7 | 11.9% | 2.8% |
| 100 | 5 | 7 | 79.7% | 2.8% |
| 100 | 10 | 8 | 100.0% | 0.0% |
| 200 | 2 | 5 | 39.2% | 3.3% |
| 200 | 5 | 5 | 99.3% | 0.6% |
| 200 | 10 | 9 | 100.0% | 0.0% |
<!-- end -->

This assumes that a regression breaks some tasks completely. A regression that makes every task slightly worse is harder to see.

A larger allowed drop can make the detectable drop larger too: small drops then count as a pass.

## False alarms on the real model (recorded)

The baseline ran 12 times on each of the 100 development tasks. The 12 runs were split at random, 4,000 times, into two "agents" of 3 runs each. Both are the same agent, so every fail is a false alarm.

<!-- table: noise -->
|  | Pass | Fail (false alarm) | Not enough evidence | Variance of passes between repeats |
| --- | --- | --- | --- | --- |
| Recorded | 70.6% | 7.8% | 21.6% | 5.8 |
| Expected if repeats are independent |  | 3.1% |  | 3.6 |
| Chance of a value this high |  | 9.5% |  | 8.8% |
<!-- end -->

- **The measured share, 7.8%, is above the 5% the gate aims for.** Twelve runs are too few to say whether that is real. If the repeats were independent, a share this high would still turn up in about 1 of 10 such checks.
- The repeats also differ from each other somewhat more than independent runs should, again within chance. If whole recordings do drift together, for example through server state, the gate would be too confident, because it assumes that they do not.
- This check used the development tasks because the no-change control had failed there. On the held-out tasks the control passed.
- Settling it needs many more recordings of the same agent. Until then, take 5% as the promise under independent runs, not as a measured fact for this model.

## Does the gate keep its promises? (simulated)

4,000 comparisons per row, allowed drop 5 points. The truth is known because it is invented. Three things to check:

- With no change on average, the gate should fail at most 5% of the time.
- With a true drop equal to the allowed drop, it should pass at most 5% of the time.
- The 90% interval should hold the truth at least 90% of the time.

"Reshuffled" means that three tasks in ten get a new pass chance while the average stays the same.

<!-- table: simulation -->
| Invented truth | Tasks | Runs | Interval holds the truth | Gate fails | Gate passes | Fails if runs count as tasks | Passes with a plain bootstrap |
| --- | --- | --- | --- | --- | --- | --- | --- |
| no change | 25 | 1 | 99.0% | 1.2% | 6.4% | 1.2% | 18.0% |
| no change | 50 | 1 | 96.5% | 2.4% | 11.4% | 2.4% | 19.8% |
| no change | 100 | 1 | 94.8% | 3.7% | 22.2% | 3.7% | 24.2% |
| no change | 200 | 1 | 94.5% | 3.6% | 38.7% | 3.6% | 39.4% |
| no change | 25 | 3 | 99.8% | 2.2% | 2.5% | 2.6% | 24.3% |
| no change | 50 | 3 | 98.7% | 3.4% | 13.6% | 3.5% | 36.2% |
| no change | 100 | 3 | 96.7% | 4.2% | 39.4% | 4.5% | 53.2% |
| no change | 200 | 3 | 95.9% | 4.0% | 71.0% | 4.2% | 77.6% |
| reshuffled | 25 | 1 | 97.6% | 1.8% | 7.2% | 1.8% | 16.9% |
| reshuffled | 50 | 1 | 96.0% | 3.1% | 11.6% | 3.1% | 18.6% |
| reshuffled | 100 | 1 | 94.8% | 3.1% | 19.4% | 3.1% | 20.4% |
| reshuffled | 200 | 1 | 93.9% | 3.8% | 33.2% | 3.8% | 34.0% |
| reshuffled | 25 | 3 | 98.6% | 3.8% | 3.8% | 6.6% | 19.2% |
| reshuffled | 50 | 3 | 97.2% | 4.0% | 12.0% | 7.0% | 25.2% |
| reshuffled | 100 | 3 | 95.6% | 3.5% | 28.4% | 6.3% | 36.6% |
| reshuffled | 200 | 3 | 93.8% | 4.5% | 51.8% | 7.5% | 57.8% |
| drop equal to the allowed drop | 25 | 1 | 96.4% | 5.6% | 2.7% | 5.6% | 7.8% |
| drop equal to the allowed drop | 50 | 1 | 94.7% | 11.1% | 2.6% | 11.1% | 5.9% |
| drop equal to the allowed drop | 100 | 1 | 93.0% | 20.0% | 4.4% | 20.0% | 5.0% |
| drop equal to the allowed drop | 200 | 1 | 92.8% | 34.4% | 4.2% | 34.4% | 4.3% |
| drop equal to the allowed drop | 25 | 3 | 98.8% | 11.3% | 0.6% | 18.0% | 6.7% |
| drop equal to the allowed drop | 50 | 3 | 97.6% | 21.0% | 1.6% | 28.9% | 6.7% |
| drop equal to the allowed drop | 100 | 3 | 95.2% | 37.8% | 2.9% | 45.8% | 5.1% |
| drop equal to the allowed drop | 200 | 3 | 93.3% | 63.8% | 3.6% | 70.8% | 5.2% |
| same, for an agent with no randomness | 25 | 1 | 100.0% | 0.5% | 0.0% | 0.5% | 27.1% |
| same, for an agent with no randomness | 50 | 1 | 99.9% | 10.4% | 0.0% | 10.4% | 8.3% |
| same, for an agent with no randomness | 100 | 1 | 95.9% | 57.4% | 3.5% | 57.4% | 3.5% |
| same, for an agent with no randomness | 200 | 1 | 92.8% | 93.2% | 6.8% | 96.9% | 6.8% |
| same, for an agent with no randomness | 25 | 3 | 100.0% | 0.6% | 0.0% | 37.0% | 27.6% |
| same, for an agent with no randomness | 50 | 3 | 99.9% | 10.4% | 0.0% | 71.8% | 8.3% |
| same, for an agent with no randomness | 100 | 3 | 96.6% | 56.8% | 3.0% | 97.0% | 3.0% |
| same, for an agent with no randomness | 200 | 3 | 93.7% | 94.0% | 6.0% | 99.9% | 6.0% |
<!-- end -->

- The first and third promise hold in every row.
- The second is broken slightly in the last scenario: 6 to 7% with 200 tasks, not 5%. The number of broken tasks is a small whole number there, and the bootstrap does not land exactly on 5%.
- A plain bootstrap passes a small, steady suite about a quarter of the time, because it sees no flips and draws an interval of zero width.
- Counting runs as tasks breaks the first promise for the reshuffled agent.
- With 25 or 50 tasks the honest answer is nearly always "not enough evidence".

## The judge model against the rules (recorded)

The same Qwen3 1.7B reads the request, the tool calls and the answer, and says CORRECT or WRONG. The rules know the right answer for every task, so they serve as **programmatic ground truth. No person labelled anything.** One run per held-out task for three agents. The judge prompt was written once and not tuned.

<!-- table: judge -->
| Runs of | Judged | Agrees with the rules | Kappa | Correct runs accepted (95%) | Wrong runs caught (95%) |
| --- | --- | --- | --- | --- | --- |
| baseline | 200 | 63.0% | 0.14 | 101/130 (69.8% to 84.0%) | 25/70 (25.5% to 47.4%) |
| short-prompt | 200 | 54.0% | 0.07 | 85/101 (75.8% to 90.0%) | 23/99 (16.0% to 32.5%) |
| small-model | 200 | 39.0% | 0.09 | 31/33 (80.4% to 98.3%) | 47/167 (21.9% to 35.4%) |
| all | 600 | 52.0% | 0.10 | 217/264 (77.1% to 86.3%) | 95/336 (23.7% to 33.3%) |
<!-- end -->

What the gate would have said with each scorer:

<!-- table: judge_gate -->
| Candidate | Scored by | Change in points (90% interval) | Gate, 1 run per task |
| --- | --- | --- | --- |
| short-prompt | rules | −14.5 (−22.4 to −6.5) | fail |
| short-prompt | judge | +7.5 (+0.5 to +14.4) | pass |
| small-model | rules | −48.5 (−54.7 to −41.8) | fail |
| small-model | judge | +2.5 (−5.0 to +10.0) | pass |
<!-- end -->

The judge is not usable as a scorer here. It accepts most runs, right or wrong, and catches fewer than a third of the wrong ones. Scored by the judge, **the gate would have passed both regressions**, including the smaller model that lost 48 points. A judge that agrees too easily hides exactly the failures a gate exists to find. A larger judge may do better. This one was measured, and this is the result.

To add human labels, open `docs/demo/label.html` through `make demo`, label the 40 runs, and compare: `python -m agent_evals labels labels.json`.

## Reproduce

| Command | Needs | Rewrites |
|---|---|---|
| `make check-results` | nothing | replays the recordings and fails if `results/` or the page data differ |
| `make bench` | nothing | the simulation, all results and these tables |
| `make record-model LLAMA_SERVER=... MODELS_DIR=...` | llama.cpp and both model files, about 2 hours | the recordings. New answers will differ |

The model files' sources and SHA-256 sums are in `scripts/record_model.py`.
