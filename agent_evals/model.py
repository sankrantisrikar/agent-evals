"""Where model answers come from: a live llama.cpp server while recording, a cassette otherwise."""

import gzip
import hashlib
import json
import threading
import time
import urllib.error
import urllib.request


class CassetteMiss(Exception):
    """The request was never recorded, so the prompt, tools or code changed since the recording."""


class CassetteError(Exception):
    """The cassette cannot be used for this run."""


def request_key(request):
    return hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()[:24]


class LiveModel:
    """Chat completions from a local llama.cpp server."""

    source = "live"

    def __init__(self, url, timeout=120):
        self.url, self.timeout = url.rstrip("/"), timeout

    def ask(self, request):
        body = json.dumps({**request, "chat_template_kwargs": {"enable_thinking": False}}).encode()
        post = urllib.request.Request(
            f"{self.url}/v1/chat/completions", body, {"Content-Type": "application/json"}
        )
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(post, timeout=self.timeout) as response:
                reply = json.load(response)
        except TimeoutError:
            return {"error": f"model timeout after {self.timeout} s", "ms": self.timeout * 1000}
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")[:300]
            return {"error": f"model error {error.code}: {detail}", "ms": _elapsed(start)}
        except (urllib.error.URLError, ConnectionError) as error:
            # The server is gone. Stop, or an outage would be recorded as bad answers.
            raise CassetteError(f"model server not reachable: {error}") from error
        message = reply["choices"][0]["message"]
        return {
            "content": message.get("content") or "",
            "tool_calls": [
                {"name": c["function"]["name"], "arguments": c["function"]["arguments"]}
                for c in message.get("tool_calls") or []
            ],
            "prompt_tokens": reply["usage"]["prompt_tokens"],
            "completion_tokens": reply["usage"]["completion_tokens"],
            "ms": _elapsed(start),
        }


def _elapsed(start):
    return round((time.perf_counter() - start) * 1000)


class Recorder:
    """Passes requests to a live model and keeps every answer."""

    source = "live"

    def __init__(self, live):
        self.live, self.answers, self.lock = live, {}, threading.Lock()

    def ask(self, request):
        answer = self.live.ask(request)
        with self.lock:
            self.answers[request_key(request)] = answer
        return answer

    def save(self, path, about):
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps({"cassette": about})]
        lines += [json.dumps({"key": k, **a}) for k, a in sorted(self.answers.items())]
        # mtime=0 keeps the bytes the same when the content is the same.
        path.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode(), mtime=0))


class Cassette:
    """Answers from a recording. Never falls back to a live model."""

    source = "recorded"

    def __init__(self, path):
        if not path.exists():
            raise CassetteError(f"no recording at {path}")
        lines = gzip.decompress(path.read_bytes()).decode().splitlines()
        self.about = json.loads(lines[0])["cassette"]
        self.answers = {}
        for line in lines[1:]:
            answer = json.loads(line)
            self.answers[answer.pop("key")] = answer
        self.used = set()

    def ask(self, request):
        key = request_key(request)
        if key not in self.answers:
            raise CassetteMiss(f"request {key} is not in the recording. Record again after a change.")
        self.used.add(key)
        return self.answers[key]
