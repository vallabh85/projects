"""Train fixed candidates, freeze validation thresholds and score the final block."""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from .data import MODES, TEST, TRAIN, VALID, Data, features, observation, reference_index
from .metrics import audit_modes, metrics, threshold_for_f2

PARAMETERS = dict(n_estimators=100, learning_rate=0.07, max_depth=3,
                  min_samples_leaf=10, random_state=42)
NAMES = ("Constant", "Logistic regression", "Boosted trees", "Boosted + derived")
LOG = logging.getLogger(__name__)


def fit(data: Data) -> tuple[dict, GradientBoostingClassifier, np.ndarray]:
    """The fourth candidate is pre-specified for the demo, independent of test scores."""
    raw, y = data.raw, data.y
    original = features(raw, engineered=False)
    expanded = features(raw, engineered=True)
    model = GradientBoostingClassifier(**PARAMETERS)
    candidates = [
        (None, original),
        (make_pipeline(StandardScaler(), LogisticRegression(max_iter=1500)), original),
        (GradientBoostingClassifier(**PARAMETERS), original),
        (model, expanded),
    ]
    fitted = []
    with threadpool_limits(limits=1):
        for name, (estimator, design) in zip(NAMES, candidates, strict=True):
            if estimator is None:
                scores = np.full(len(y), y[TRAIN].mean())
                threshold = 0.5  # All-clear baseline, intentionally untuned.
            else:
                estimator.fit(design[TRAIN], y[TRAIN])
                scores = np.round(estimator.predict_proba(design)[:, 1], 9)
                threshold = threshold_for_f2(y[VALID], scores[VALID])
            fitted.append((name, scores, threshold))

    results = []
    for name, scores, threshold in fitted:
        result = {
            "name": name,
            "threshold": threshold,
            "validation": metrics(y[VALID], scores[VALID], threshold),
            "test": metrics(y[TEST], scores[TEST], threshold),
        }
        results.append(result)
        LOG.info("%s threshold %.6f, test %s", name, threshold, result["test"])

    _, scores, threshold = fitted[-1]
    alerts = scores[TEST] >= threshold
    report = {
        "source_sha256": data.digest,
        "partitions": {
            label: {"observations": len(y[s]), "failures": int(y[s].sum())}
            for label, s in (("train", TRAIN), ("validation", VALID), ("test", TEST))
        },
        "tree_params": PARAMETERS,
        "models": results,
        "audit": audit_modes(data.modes[TEST], MODES, y[TEST], alerts),
        "default_0_5": metrics(y[TEST], scores[TEST], 0.5),
    }
    return report, model, scores[TEST]


def pack_model(model: GradientBoostingClassifier) -> dict:
    """Export only numbers needed for inference. No Python object deserialization."""
    trees = []
    for estimator in model.estimators_[:, 0]:
        tree = estimator.tree_
        nodes = []
        for i in range(tree.node_count):
            left = int(tree.children_left[i])
            if left == -1:
                nodes.append(float(tree.value[i, 0, 0] * model.learning_rate))
            else:
                nodes.append([int(tree.feature[i]), float(tree.threshold[i]),
                              left, int(tree.children_right[i])])
        trees.append(nodes)
    p0, p1 = model.init_.class_prior_
    return {"bias": float(np.log(p1 / p0)), "trees": trees}


def write_outputs(data: Data, output: Path, reports: Path) -> None:
    """Publish a compact inference bundle and independently auditable row predictions."""
    report, model, scores = fit(data)
    reports.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    (reports / "metrics.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    cases = []
    with (reports / "predictions.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["udi", "label", "score", "alert"])
        threshold = report["models"][-1]["threshold"]
        for i, score in enumerate(scores, TEST.start):
            label = int(data.y[i])
            writer.writerow([i + 1, label, f"{score:.9f}", int(score >= threshold)])
            cases.append([*observation(data.raw[i]), label, float(score)])
    ref = reference_index(data.raw[TRAIN])
    bundle = {
        "model": pack_model(model), "results": report, "cases": cases,
        "reference": observation(data.raw[ref]), "referenceId": ref + 1,
        "startId": TEST.start + 1,
        "bounds": [
            [float(col.min()), float(col.max())] for col in data.raw[:, 1:].T
        ],
    }
    (output / "bundle.json").write_text(
        json.dumps(bundle, allow_nan=False, separators=(",", ":")), encoding="utf-8",
    )
