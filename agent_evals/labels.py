"""Human labels, collected with docs/demo/label.html. None are shipped with this repository."""

import json


class LabelError(Exception):
    """The label file cannot be used."""


def load_labels(path):
    """{(config, task, repeat): True, False or None}. The file must name the person who labelled."""
    data = json.loads(path.read_text())
    if not str(data.get("labeler", "")).strip():
        raise LabelError("the file does not say who made the labels")
    labels = {}
    for row in data.get("labels", []):
        key = (row["config"], row["task"], row["repeat"])
        if key in labels:
            raise LabelError(f"{key} is labelled twice")
        if row["label"] not in ("correct", "wrong", "unsure"):
            raise LabelError(f"unknown label {row['label']!r}")
        labels[key] = {"correct": True, "wrong": False, "unsure": None}[row["label"]]
    if not labels:
        raise LabelError("the file holds no labels")
    return labels
