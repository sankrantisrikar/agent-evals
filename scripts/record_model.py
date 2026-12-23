"""Record model answers from a local llama.cpp server. Needs the model files; nothing else does.

python scripts/record_model.py --server PATH/llama-server --models DIR --split dev --configs baseline
"""

import argparse
import collections
import datetime
import os
import platform
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from agent_evals import judge, runs, tasks  # noqa: E402
from agent_evals.agent import load_configs  # noqa: E402
from agent_evals.model import LiveModel, Recorder  # noqa: E402

MODELS = {
    "qwen3-1.7b": (
        "Qwen3-1.7B-Q8_0.gguf",
        "Qwen/Qwen3-1.7B-GGUF@90862c4b9d2787eaed51d12237eafdfe7c5f6077",
        "061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a",
    ),
    "qwen3-0.6b": (
        "Qwen3-0.6B-Q8_0.gguf",
        "Qwen/Qwen3-0.6B-GGUF@23749fefcc72300e3a2ad315e1317431b06b590a",
        "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031",
    ),
}
WORKERS = 4


class Server:
    """A llama.cpp server on a free port, stopped when the block ends."""

    def __init__(self, binary, model_file):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        self.command = [binary, "-m", str(model_file), "--host", "127.0.0.1", "--port", str(port), "--jinja",
                        "-ngl", "99", "-c", str(4096 * WORKERS), "-np", str(WORKERS)]  # fmt: skip

    def __enter__(self):
        self.process = subprocess.Popen(self.command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(240):
            try:
                urllib.request.urlopen(f"{self.url}/health", timeout=2)
                return self.url
            except OSError:
                if self.process.poll() is not None:
                    raise SystemExit("llama-server stopped while starting") from None
                time.sleep(0.5)
        self.process.terminate()
        raise SystemExit("llama-server did not become ready")

    def __exit__(self, *_):
        self.process.terminate()
        self.process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True)
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--split", choices=("dev", "heldout"), required=True)
    parser.add_argument("--configs", nargs="+", default=[])
    parser.add_argument("--judge", action="store_true", help="judge the first repeat of recorded runs")
    parser.add_argument("--repeats", type=int, default=runs.REPEATS)
    args = parser.parse_args()
    version = subprocess.run([args.server, "--version"], capture_output=True, text=True)
    build = (version.stdout + version.stderr).strip().splitlines()[0]

    configs = load_configs()
    for model in dict.fromkeys(configs[c]["model"] for c in args.configs):
        with Server(args.server, args.models / MODELS[model][0]) as url:
            for name in (c for c in args.configs if configs[c]["model"] == model):
                start = time.time()
                about = describe(model, build)
                result = runs.record(args.split, name, LiveModel(url), about, args.repeats, WORKERS)
                report(name, result, time.time() - start)

    if args.judge:
        with Server(args.server, args.models / MODELS[judge.MODEL][0]) as url:
            record_judge(args.split, Recorder(LiveModel(url)), describe(judge.MODEL, build))


def describe(model, build):
    return {
        "model": model,
        "model_source": MODELS[model][1],
        "model_sha256": MODELS[model][2],
        "llama_cpp": build,
        "machine": f"{platform.machine()} {platform.system()}, {WORKERS} requests at a time",
        "recorded": datetime.date.today().isoformat(),
        "load_average_at_start": round(os.getloadavg()[0], 1),
    }


def record_judge(split, recorder, about):
    suite = {t["id"]: t for t in tasks.load(split)[1]}
    for name in judge.CONFIGS:
        episodes = [e for e in runs.replay(split, name)["episodes"] if e["repeat"] == 0]
        labels = [judge.ask_judge(suite[e["task"]], e, recorder) for e in episodes]
        print(name, judge.agreement([e["passed"] for e in episodes], labels), flush=True)
    recorder.save(runs.cassette_path(split, "judge"), about)


def report(name, result, seconds):
    episodes = result["episodes"]
    passed = sum(e["passed"] for e in episodes)
    print(f"{name}: {passed}/{len(episodes)} passed in {seconds:.0f} s", flush=True)
    families = collections.defaultdict(list)
    for e in episodes:
        families[e["task"].rsplit("-", 1)[0]].append(e["passed"])
    print("  ", {f: f"{sum(v)}/{len(v)}" for f, v in families.items()})
    print("  ", collections.Counter(e["end"] for e in episodes), flush=True)


if __name__ == "__main__":
    main()
