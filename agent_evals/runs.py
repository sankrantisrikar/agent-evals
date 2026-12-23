"""Run a configuration over a split, live or from its recording."""

from concurrent.futures import ThreadPoolExecutor

from agent_evals import tasks
from agent_evals.agent import ROOT, load_configs, run_episode
from agent_evals.model import Cassette, Recorder

REPEATS = 3


def cassette_path(split, config_name):
    return ROOT / "cassettes" / split / f"{config_name}.jsonl.gz"


def run(split, config_name, model, repeats=REPEATS, workers=1):
    world, suite = tasks.load(split)
    config = load_configs()[config_name]
    jobs = [(task, repeat) for task in suite for repeat in range(repeats)]

    def one(job):
        task, repeat = job
        return run_episode(task, config_name, config, repeat, model, world)

    if workers == 1:
        episodes = [one(job) for job in jobs]
    else:
        with ThreadPoolExecutor(workers) as pool:
            episodes = list(pool.map(one, jobs))
    return {
        "config": config_name,
        "split": split,
        "tasks_version": tasks.fingerprint(),
        "source": model.source,
        "repeats": repeats,
        "episodes": episodes,
    }


def replay(split, config_name):
    cassette = Cassette(cassette_path(split, config_name))
    result = run(split, config_name, cassette, cassette.about["repeats"])
    result["recording"] = cassette.about
    return result


def record(split, config_name, live, about, repeats=REPEATS, workers=4):
    recorder = Recorder(live)
    result = run(split, config_name, recorder, repeats, workers)
    recorder.save(cassette_path(split, config_name), {**about, "repeats": repeats})
    return result
