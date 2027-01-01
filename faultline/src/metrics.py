"""Operating points and ranking metrics for imbalanced binary classification."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import average_precision_score, precision_recall_curve


def threshold_for_f2(labels: np.ndarray, scores: np.ndarray) -> float:
    """Pick on validation data alone. Prefer a higher threshold for exact ties."""
    if np.unique(labels).size != 2:
        raise ValueError("Validation must contain both outcomes")
    precision, recall, thresholds = precision_recall_curve(labels, scores)
    p, r = precision[:-1], recall[:-1]
    f2 = np.divide(5 * p * r, 4 * p + r, out=np.zeros_like(p), where=(4 * p + r) > 0)
    return float(thresholds[np.flatnonzero(f2 == f2.max())[-1]])


def metrics(y: np.ndarray, scores: np.ndarray, threshold: float) -> dict:
    """The positive label is always machine failure. Equality triggers an alert."""
    actual = y.astype(bool)
    alert = scores >= threshold
    tp = int(np.sum(actual & alert))
    fp = int(np.sum(~actual & alert))
    fn = int(np.sum(actual & ~alert))
    tn = int(np.sum(~actual & ~alert))
    return {
        "tn": tn, "fp": fp, "fn": fn, "tp": tp,
        "precision": round(tp / max(1, tp + fp), 6),
        "recall": round(tp / max(1, tp + fn), 6),
        "f2": round(5 * tp / max(1, 5 * tp + 4 * fn + fp), 6),
        "accuracy": round((tp + tn) / len(y), 6),
        "average_precision": round(float(average_precision_score(y, scores)), 6),
    }


def audit_modes(modes: np.ndarray, names: tuple[str, ...],
                truth: np.ndarray, alerts: np.ndarray) -> dict:
    """Count only positive outcomes. Flags may overlap and need not explain all labels."""
    masks = {name: modes[:, i].astype(bool) for i, name in enumerate(names)}
    masks["unflagged"] = ~modes.any(axis=1)
    return {
        name: {
            "failures": int(np.sum(mask & (truth == 1))),
            "detected": int(np.sum(mask & (truth == 1) & alerts)),
        }
        for name, mask in masks.items()
    }
