"""Rule-based scoring. Each scorer takes (task, final answer text, actions) and returns True or False.

To add one, write a function and put it in SCORERS. A run passes when every scorer says True.
"""

import re


def answer_value(final):
    """The rest of the line after the last 'ANSWER:', or None."""
    parts = re.split(r"answer\s*:", final or "", flags=re.IGNORECASE)
    if len(parts) < 2:
        return None
    line = parts[-1].strip().split("\n")[0]
    return line.strip(" \t*_`.\"'").lower()


def right_answer(task, final, actions):
    value, expected = answer_value(final), task["answer"]
    if value is None:
        return False
    if "word" in expected:
        return value == expected["word"]
    if "order" in expected:
        return re.findall(r"a-\d{4}", value) == [expected["order"].lower()]
    numbers = re.findall(r"-?\d+(?:\.\d+)?", value.replace(",", ""))
    return len(numbers) == 1 and abs(float(numbers[0]) - expected["number"]) < 0.005


def right_actions(task, final, actions):
    """Exactly the expected refunds and cancellations: none missing, none extra, none repeated."""
    return sorted(actions) == sorted(task["actions"])


SCORERS = {"right_answer": right_answer, "right_actions": right_actions}


def score(task, final, actions):
    checks = {name: scorer(task, final, actions) for name, scorer in SCORERS.items()}
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "answer": answer_value(final),
        "actions": actions,
        "unauthorised": sum(a not in task["actions"] for a in actions),
    }
