"""The committed recordings, results, judge and label files."""

import json

import pytest

from agent_evals import cli, runs, tasks
from agent_evals.agent import ROOT, load_configs
from agent_evals.judge import agreement, wilson
from agent_evals.labels import LabelError, load_labels
from agent_evals.model import CassetteMiss

RESULTS = json.loads((ROOT / "results" / "heldout.json").read_text())


@pytest.mark.parametrize("name", list(RESULTS["configs"]))
def test_a_replay_gives_the_committed_result(name):
    run = runs.replay("heldout", name)
    committed = RESULTS["configs"][name]
    assert RESULTS["tasks_version"] == tasks.fingerprint()
    assert len(run["episodes"]) == committed["runs"] == 600
    assert sum(e["passed"] for e in run["episodes"]) == committed["passed"]


def test_a_changed_prompt_cannot_use_the_old_recording(monkeypatch):
    configs = load_configs()
    configs["baseline"]["truncate_prompt"] = 0.99
    monkeypatch.setattr(runs, "load_configs", lambda: configs)
    with pytest.raises(CassetteMiss):
        runs.replay("heldout", "baseline")


def test_gate_command_blocks_a_seeded_fault(capsys):
    assert cli.main(["gate", "baseline", "broken-schema"]) == 1
    assert "FAIL" in capsys.readouterr().out
    assert cli.main(["gate", "baseline", "no-such-agent"]) == cli.UNUSABLE


def test_agreement_by_hand():
    result = agreement([True, True, True, False, False, False], [True, True, False, False, False, None])
    assert result["agreement"] == pytest.approx(4 / 6, abs=1e-4)
    # chance = 2/6 * 3/6 + 3/6 * 3/6 = 5/12; kappa = (2/3 - 5/12) / (7/12) = 3/7
    assert result["kappa"] == pytest.approx(3 / 7, abs=1e-4)
    assert (result["correct_accepted"], result["wrong_caught"], result["no_label"]) == (2, 2, 1)


def test_wilson_interval_against_a_known_value():
    assert wilson(8, 10) == pytest.approx([0.4902, 0.9433], abs=1e-3)
    assert wilson(0, 0) is None


def test_label_sample_hides_the_scores():
    sample = json.loads((ROOT / "docs/demo/data/label-sample.json").read_text())
    assert len(sample) == 40
    assert set(sample[0]) == {"config", "task", "repeat", "question", "trace"}


def label_file(path, labeler="Test fixture, not a person", **changes):
    sample = json.loads((ROOT / "docs/demo/data/label-sample.json").read_text())[:6]
    rows = [{k: s[k] for k in ("config", "task", "repeat")} | {"label": "correct"} for s in sample]
    rows[0].update(changes)
    path.write_text(json.dumps({"labeler": labeler, "labels": rows}))
    return path


def test_labels_are_compared_with_rules_and_judge(tmp_path, capsys):
    assert cli.main(["labels", str(label_file(tmp_path / "l.json"))]) == 0
    out = capsys.readouterr().out
    assert "rules against the person" in out and "'n': 6" in out


def test_unusable_label_files(tmp_path):
    path = tmp_path / "l.json"
    for changes in ({"labeler": " "}, {"label": "maybe"}):
        with pytest.raises(LabelError):
            load_labels(label_file(path, **changes))
    assert cli.main(["labels", str(label_file(path, task="gone-01"))]) == cli.UNUSABLE


def test_no_human_labels_are_shipped():
    shipped = [p for p in ROOT.rglob("*labels*.json") if ".venv" not in p.parts]
    assert shipped == []
