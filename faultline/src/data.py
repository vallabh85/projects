"""Read-only ordered split and an explicit allowlist of sensor inputs."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from tools.fetch_data import DEST, validate

GRADES = ("L", "M", "H")
INPUTS = (
    "Type", "Air temperature [K]", "Process temperature [K]",
    "Rotational speed [rpm]", "Torque [Nm]", "Tool wear [min]",
)
MODES = ("TWF", "HDF", "PWF", "OSF", "RNF")
TRAIN = slice(0, 6000)
VALID = slice(6000, 8000)
TEST = slice(8000, 10000)


@dataclass(frozen=True)
class Data:
    """Keep all outcome and audit fields separate from the six model inputs."""

    raw: np.ndarray
    y: np.ndarray
    modes: np.ndarray
    digest: str


def read(path: Path = DEST) -> Data:
    """The first column encodes product grade as 0, 1 or 2 before one-hot encoding."""
    if not path.is_file():
        raise FileNotFoundError("Run 'python tools/fetch_data.py' from the project first.")
    source = path.read_bytes()
    digest = validate(source)
    rows = list(csv.DictReader(io.StringIO(source.decode("utf-8-sig"))))
    observations = [
        [GRADES.index(row["Type"]), *(float(row[name]) for name in INPUTS[1:])]
        for row in rows
    ]
    return Data(
        np.asarray(observations, dtype=float),
        np.array([int(row["Machine failure"]) for row in rows]),
        np.array([[int(row[name]) for name in MODES] for row in rows]),
        digest,
    )


def features(raw: np.ndarray, engineered: bool) -> np.ndarray:
    """Expand grade, then optionally add heat gap, mechanical power and wear × torque."""
    if raw.ndim != 2 or raw.shape[1] != 6 or not np.isfinite(raw).all():
        raise ValueError("Expected six finite inputs per observation")
    if not np.isin(raw[:, 0], (0, 1, 2)).all():
        raise ValueError("Unknown grade")
    grade = np.eye(3)[raw[:, 0].astype(int)]
    base = np.column_stack((grade, raw[:, 1:]))
    if not engineered:
        return base
    air, process, speed, torque, wear = raw[:, 1:].T
    return np.column_stack((
        base, process - air, speed * torque * (np.pi / 30), wear * torque,
    ))


def reference_index(raw_train: np.ndarray) -> int:
    """Choose a typical actual training row without looking at any failure labels."""
    numeric = raw_train[:, 1:]
    distances = (numeric - np.median(numeric, axis=0)) / numeric.std(axis=0)
    majority = np.bincount(raw_train[:, 0].astype(int)).argmax()
    penalty = raw_train[:, 0] != majority
    return int(np.argmin(np.square(distances).sum(axis=1) + penalty))


def observation(row: np.ndarray) -> list:
    """Compact JSON input order shared with web/engine.js."""
    grade, air, process, speed, torque, wear = row
    return [GRADES[int(grade)], float(air), float(process), int(speed), float(torque), int(wear)]
