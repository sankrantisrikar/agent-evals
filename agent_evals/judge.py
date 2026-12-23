"""An optional judge model, and how far it can be trusted.

The judge never feeds the gate. It is calibrated against the rule-based scorers, which know the
right answer for every task. That is programmatic ground truth, not human judgement.
"""

import math

from agent_evals.agent import ROOT, seed_for

MODEL = "qwen3-1.7b"
CONFIGS = ("baseline", "short-prompt", "small-model")


def judge_request(task, episode):
    lines = [f"Customer: {task['question']}", ""]
    for step in episode["trace"]:
        if step["type"] == "tool":
            lines += [f"Tool call: {step['name']}({step['arguments']})", f"Result: {step['result']}"]
        elif step["type"] == "answer":
            lines += ["", f"Final answer: {step['text']}"]
        else:
            lines += ["", "The agent stopped without an answer."]
    return {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": (ROOT / "prompts" / "judge.txt").read_text()},
            {"role": "user", "content": "\n".join(lines)},
        ],
        "temperature": 0,
        "max_tokens": 8,
        "seed": seed_for("judge", task["id"], episode["repeat"], 0),
    }


def ask_judge(task, episode, model):
    """True for correct, False for wrong, None when the reply is neither."""
    words = model.ask(judge_request(task, episode)).get("content", "").upper().split()
    first = words[0].strip(".*:") if words else ""
    return {"CORRECT": True, "WRONG": False}.get(first)


def wilson(successes, total, z=1.96):
    """95% interval for a share."""
    if not total:
        return None
    rate = successes / total
    centre = (rate + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(rate * (1 - rate) / total + z * z / (4 * total**2)) / (1 + z * z / total)
    return [round(centre - half, 4), round(centre + half, 4)]


def agreement(reference, labels):
    """Compare True/False labels with a reference. A missing label counts as a disagreement."""
    pairs = list(zip(reference, labels, strict=True))
    n = len(pairs)
    good = [label for truth, label in pairs if truth]
    bad = [label for truth, label in pairs if not truth]
    agree = sum(truth == label for truth, label in pairs) / n
    said_good = sum(label is True for label in labels) / n
    said_bad = sum(label is False for label in labels) / n
    by_chance = said_good * len(good) / n + said_bad * len(bad) / n
    accepted, caught = sum(x is True for x in good), sum(x is False for x in bad)
    return {
        "n": n,
        "agreement": round(agree, 4),
        "kappa": round((agree - by_chance) / (1 - by_chance), 4) if by_chance < 1 else None,
        "reference_correct": len(good),
        "reference_wrong": len(bad),
        "correct_accepted": accepted,
        "correct_accepted_interval": wilson(accepted, len(good)),
        "wrong_caught": caught,
        "wrong_caught_interval": wilson(caught, len(bad)),
        "no_label": sum(label is None for label in labels),
    }
