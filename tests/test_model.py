"""Recording and replay, and the live client against a fake server."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from agent_evals.model import Cassette, CassetteError, CassetteMiss, LiveModel, Recorder

CALL = {"id": "x9", "function": {"name": "f", "arguments": "{}"}}
REPLY = {
    "choices": [{"message": {"content": "", "tool_calls": [CALL]}}],
    "usage": {"prompt_tokens": 5, "completion_tokens": 2},
}


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if request.get("wait"):
                time.sleep(request["wait"])
            self.send_response(request.get("status", 200))
            self.end_headers()
            self.wfile.write(json.dumps(REPLY).encode())

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}"
    http.shutdown()
    http.server_close()


def test_recording_replays_the_same_answers(server, tmp_path):
    recorder = Recorder(LiveModel(server))
    request = {"messages": ["hello"], "seed": 1}
    live = recorder.ask(request)
    assert live["tool_calls"] == [{"name": "f", "arguments": "{}"}]
    recorder.save(tmp_path / "a.gz", {"model": "fake"})
    recorder.save(tmp_path / "b.gz", {"model": "fake"})
    assert (tmp_path / "a.gz").read_bytes() == (tmp_path / "b.gz").read_bytes()

    cassette = Cassette(tmp_path / "a.gz")
    assert cassette.ask(request) == live and cassette.source == "recorded"
    with pytest.raises(CassetteMiss):
        cassette.ask({**request, "messages": ["hello!"]})


def test_missing_recording_is_an_error(tmp_path):
    with pytest.raises(CassetteError):
        Cassette(tmp_path / "none.gz")


def test_slow_model_and_server_error_become_failed_answers(server):
    assert "timeout" in LiveModel(server, timeout=0.2).ask({"wait": 0.6})["error"]
    assert "500" in LiveModel(server).ask({"status": 500})["error"]


def test_a_dead_server_stops_the_recording():
    with pytest.raises(CassetteError, match="not reachable"):
        LiveModel("http://127.0.0.1:9").ask({})
