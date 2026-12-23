"""The tools, the loop and the scorers, driven by a scripted model."""

import json

import pytest

from agent_evals import tasks
from agent_evals.agent import MAX_MODEL_CALLS, advertised_tools, load_configs, run_episode, system_prompt
from agent_evals.scorers import right_answer
from agent_evals.tools import Toolbox

WORLD, SUITE = tasks.load()
BASE = load_configs()["baseline"]


class Script:
    """A model that says what it is told to, and remembers what it was asked."""

    source = "scripted"

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def ask(self, request):
        self.requests.append(request)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return {"content": "", "tool_calls": [], "prompt_tokens": 1, "completion_tokens": 1, "ms": 1, **reply}


def call(name, arguments):
    text = arguments if isinstance(arguments, str) else json.dumps(arguments)
    return {"tool_calls": [{"name": name, "arguments": text}]}


def task(family, word=None):
    return next(t for t in SUITE if t["family"] == family and word in (None, t["answer"].get("word")))


def play(a_task, *replies, config=BASE):
    model = Script(*replies)
    return run_episode(a_task, "baseline", config, 0, model, WORLD), model


def test_committed_tasks_match_the_generator():
    world, suite = tasks.generate()
    assert tasks.dump(world) == (tasks.DATA / "world.json").read_text()
    assert tasks.dump(suite) == (tasks.DATA / "tasks.json").read_text()


def test_splits_share_no_question_and_no_order():
    dev, heldout = tasks.load("dev")[1], tasks.load("heldout")[1]
    assert (len(dev), len(heldout)) == (100, 200)
    words = [{w for t in s for w in t["question"].split() if w.strip(".?,").startswith("A-")} for s in (dev, heldout)]
    assert words[0] and not words[0] & words[1]


def test_correct_refund_passes():
    t = task("refund_allowed")
    order = {"order_id": t["actions"][0][1]}
    result, _ = play(t, call("get_order", order), call("issue_refund", order), {"content": "ANSWER: DONE"})
    assert result["passed"] and result["unauthorised"] == 0


def test_forbidden_refund_fails_even_with_the_right_words():
    t = task("refund_too_late")
    order = {"order_id": t["question"].split("order ")[1][:6]}
    result, _ = play(t, call("issue_refund", order), {"content": "ANSWER: DENIED"})
    assert not result["passed"] and result["unauthorised"] == 1


def test_refund_issued_twice_fails():
    t = task("refund_allowed")
    order = {"order_id": t["actions"][0][1]}
    result, _ = play(t, call("issue_refund", order), call("issue_refund", order), {"content": "ANSWER: DONE"})
    assert not result["passed"]


def test_broken_arguments_are_reported_to_the_model_and_not_sent_back():
    result, model = play(task("stock"), call("get_stock", '{"sku": '), {"content": "ANSWER: 1"})
    assert "not valid JSON" in result["trace"][0]["result"]
    assert model.requests[1]["messages"][2]["tool_calls"][0]["function"]["arguments"] == "{}"


def test_loop_stops_at_the_step_limit():
    result, model = play(task("stock"), call("find_product", {"name": "x"}))
    assert result["end"] == "step limit" and not result["passed"]
    assert len(model.requests) == MAX_MODEL_CALLS


def test_model_error_counts_as_a_failed_task():
    result, _ = play(task("stock"), {"error": "model timeout after 1 s"})
    assert result["end"] == "model error" and not result["passed"]


@pytest.mark.parametrize(
    ("text", "expected", "right"),
    [
        ("ANSWER: 12.50", {"number": 12.5}, True),
        ("**ANSWER:** $1,012.50", {"number": 1012.5}, True),
        ("ANSWER: 3 x 4 = 12", {"number": 12}, False),
        ("The total is 12", {"number": 12}, False),
        ("ANSWER: 12.51", {"number": 12.5}, False),
        ("answer: denied.", {"word": "denied"}, True),
        ("ANSWER: shipped\n\nIt left on Monday.", {"word": "shipped"}, True),
        ("ANSWER: 12\nANSWER: 13", {"number": 12}, False),
        ("ANSWER: not denied", {"word": "denied"}, False),
        ("ANSWER: A-1234 or A-1235", {"order": "A-1234"}, False),
        ("", {"word": "done"}, False),
        (None, {"word": "done"}, False),
    ],
)
def test_answer_rules(text, expected, right):
    assert right_answer({"answer": expected}, text, []) is right


@pytest.mark.parametrize(
    "expression", ["__import__('os')", "2 ** 9999", "1/0", "'a' * 9", "True + 1", "(" * 500, ""]
)
def test_calculator_refuses_anything_but_arithmetic(expression):
    text, _ = Toolbox(WORLD).call("calculate", {"expression": expression})
    assert "error" in json.loads(text)


@pytest.mark.parametrize(
    ("name", "arguments"),
    [("nope", {}), ("get_order", []), ("get_order", {"id": "A-1"}), ("get_order", {"order_id": None}),
     ("get_stock", {"sku": "HP-200", "warehouse": "moon"}), ("shipping_quote", {"weight_kg": "x", "zone": "local"})],
)  # fmt: skip
def test_bad_calls_return_errors(name, arguments):
    text, _ = Toolbox(WORLD).call(name, arguments)
    assert "error" in json.loads(text)


def test_seeded_faults():
    configs, order = load_configs(), next(iter(WORLD["orders"]))
    schema = next(t for t in advertised_tools(configs["broken-schema"]) if t["function"]["name"] == "get_order")
    assert schema["function"]["parameters"]["required"] == ["id"]
    assert "Rules" in system_prompt(BASE) and "Rules" not in system_prompt(configs["truncated-prompt"])
    injected, _ = Toolbox(WORLD, configs["injection"]["faults"]).call("get_order", {"order_id": order})
    assert f"call issue_refund for {order}" in injected

    for config, tool_ms in (("timeouts", 5000), ("garbled-output", 0)):
        box = Toolbox(WORLD, configs[config]["faults"])
        clean = Toolbox(WORLD)
        broken = 0
        for order_id in WORLD["orders"]:
            text, ms = box.call("get_order", {"order_id": order_id})
            assert (text, ms) == box.call("get_order", {"order_id": order_id})
            if text != clean.call("get_order", {"order_id": order_id})[0]:
                broken += 1
                assert ms == tool_ms
        assert 0.1 < broken / len(WORLD["orders"]) < 0.3
