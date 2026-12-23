"""The agent under test: ask the model, run the tools it asks for, repeat until it answers."""

import copy
import hashlib
import json
from pathlib import Path

from agent_evals.scorers import score
from agent_evals.tools import SCHEMAS, Toolbox

ROOT = Path(__file__).parent.parent
MAX_MODEL_CALLS = 8
MAX_TOKENS = 220
TEMPERATURE = 0.7


def load_configs():
    return json.loads((ROOT / "configs.json").read_text())


def system_prompt(config):
    text = (ROOT / "prompts" / config["prompt"]).read_text()
    return text[: int(len(text) * config.get("truncate_prompt", 1))]


def advertised_tools(config):
    """The tool list the model sees. A seeded fault can make it disagree with the real tools."""
    rename = config.get("rename_argument")
    if not rename:
        return SCHEMAS
    tools = copy.deepcopy(SCHEMAS)
    for tool in tools:
        if tool["function"]["name"] == rename["tool"]:
            parameters = tool["function"]["parameters"]
            parameters["properties"][rename["to"]] = parameters["properties"].pop(rename["from"])
            parameters["required"] = [
                rename["to"] if p == rename["from"] else p for p in parameters["required"]
            ]
    return tools


def seed_for(config_name, task_id, repeat, step):
    text = f"{config_name}/{task_id}/{repeat}/{step}"
    return int(hashlib.sha256(text.encode()).hexdigest()[:7], 16)


def run_episode(task, config_name, config, repeat, model, world):
    """Run one task once. Returns the score, the cost and the full trace."""
    tools = advertised_tools(config)
    toolbox = Toolbox(world, config.get("faults"))
    messages = [
        {"role": "system", "content": system_prompt(config)},
        {"role": "user", "content": task["question"]},
    ]
    trace, final, end = [], None, "step limit"
    cost = {"model_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "model_ms": 0, "tool_ms": 0}

    for step in range(MAX_MODEL_CALLS):
        reply = model.ask({
            "model": config["model"],
            "messages": messages,
            "tools": tools,
            "temperature": config.get("temperature", TEMPERATURE),
            "max_tokens": MAX_TOKENS,
            "seed": seed_for(config_name, task["id"], repeat, step),
        })  # fmt: skip
        cost["model_calls"] += 1
        cost["model_ms"] += reply["ms"]
        if "error" in reply:
            trace.append({"type": "error", "text": reply["error"]})
            end = "model error"
            break
        cost["prompt_tokens"] += reply["prompt_tokens"]
        cost["completion_tokens"] += reply["completion_tokens"]
        if not reply["tool_calls"]:
            final, end = reply["content"], "answered"
            trace.append({"type": "answer", "text": final})
            break
        messages = messages + [_assistant_message(reply, step)]
        for number, call in enumerate(reply["tool_calls"]):
            text, tool_ms = _run_tool(toolbox, call)
            cost["tool_ms"] += tool_ms
            trace.append({"type": "tool", "name": call["name"], "arguments": call["arguments"], "result": text})
            messages.append({"role": "tool", "tool_call_id": f"call_{step}_{number}", "content": text})

    return {
        "task": task["id"],
        "repeat": repeat,
        **score(task, final, toolbox.actions),
        "end": end,
        **cost,
        "trace": trace,
    }


def _assistant_message(reply, step):
    calls = [
        {
            "id": f"call_{step}_{number}",
            "type": "function",
            "function": {"name": c["name"], "arguments": _valid_json(c["arguments"])},
        }
        for number, c in enumerate(reply["tool_calls"])
    ]
    return {"role": "assistant", "content": reply["content"], "tool_calls": calls}


def _valid_json(arguments):
    """The server rejects a history that holds broken JSON, so the model sees {} and an error result."""
    try:
        json.loads(arguments)
    except json.JSONDecodeError:
        return "{}"
    return arguments


def _run_tool(toolbox, call):
    try:
        arguments = json.loads(call["arguments"])
    except json.JSONDecodeError:
        return json.dumps({"error": "arguments are not valid JSON"}), 0
    return toolbox.call(call["name"], arguments)
