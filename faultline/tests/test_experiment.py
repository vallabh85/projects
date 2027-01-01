"""Contracts for source validation, leakage, evaluation and reproducibility."""

import csv
import json
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np
from sklearn.metrics import fbeta_score

from src.data import INPUTS, MODES, TEST, TRAIN, VALID, features, read, reference_index
from src.experiment import fit
from src.metrics import audit_modes, metrics, threshold_for_f2
from tools.fetch_data import DEST, validate

ROOT = Path(__file__).resolve().parents[1]


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read()

    def test_bad_source_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "header"):
            validate(b"wrong,columns")
        raw = DEST.read_bytes()
        with self.assertRaisesRegex(ValueError, "Dataset changed"):
            validate(raw.replace(b"298.1", b"298.2", 1))

    def test_no_ids_or_failure_indicators_in_training_inputs(self):
        forbidden = {"UDI", "Product ID", "Machine failure", *MODES}
        self.assertFalse(forbidden.intersection(INPUTS))
        self.assertEqual(self.data.raw.shape, (10000, 6))
        self.assertEqual(features(self.data.raw, False).shape[1], 8)
        self.assertEqual(features(self.data.raw, True).shape[1], 11)

    def test_partitions_are_disjoint_and_cover_the_dataset(self):
        indices = np.arange(self.data.y.size)
        blocks = [indices[part] for part in (TRAIN, VALID, TEST)]
        np.testing.assert_array_equal(np.concatenate(blocks), indices)
        self.assertEqual(list(map(len, blocks)), [6000, 2000, 2000])

    def test_sensor_units_and_grade(self):
        row = np.array([[1, 300, 311, 1500, 40, 200]], dtype=float)
        encoded = features(row, True)[0]
        np.testing.assert_array_equal(encoded[:3], [0, 1, 0])
        np.testing.assert_allclose(encoded[-3:], [11, 2000 * np.pi, 8000])

    def test_bad_dimensions_nan_and_unknown_grades(self):
        for row in (np.zeros((1, 7)), np.full((1, 6), np.nan), np.full((1, 6), 3)):
            with self.subTest(values=row), self.assertRaises(ValueError):
                features(row, True)

    def test_reference_is_from_training_rows(self):
        index = reference_index(self.data.raw[TRAIN])
        self.assertIn(index, range(TRAIN.stop))


class MetricTests(unittest.TestCase):
    def test_validation_cutoff_matches_brute_force_f2(self):
        y = np.array([0, 1, 0, 1, 1, 0])
        scores = np.array([0.13, 0.28, 0.09, 0.28, 0.21, 0.23])
        _, best = max((fbeta_score(y, scores >= x, beta=2), x) for x in scores)
        self.assertEqual(threshold_for_f2(y, scores), best)

    def test_equal_score_is_an_alert(self):
        result = metrics(np.array([1, 0, 0, 1]), np.array([0.5, 0.8, 0.4, 0.2]), 0.5)
        for key in ("tp", "tn", "fp", "fn"):
            self.assertEqual(result[key], 1)
        self.assertEqual(result["f2"], 0.5)

    def test_no_positive_predictions(self):
        result = metrics(np.array([1, 0]), np.array([0.1, 0.1]), 0.5)
        self.assertEqual(result["precision"], 0)
        self.assertEqual(result["recall"], 0)
        self.assertEqual(result["average_precision"], 0.5)

    def test_single_class_validation_fails_explicitly(self):
        with self.assertRaises(ValueError):
            threshold_for_f2(np.zeros(4), np.zeros(4))

    def test_failure_flags_can_overlap_or_be_missing(self):
        result = audit_modes(np.array([[1, 1], [0, 0], [1, 0]]), ("a", "b"),
                             np.array([1, 1, 0]), np.array([True, False, True]))
        self.assertEqual(result["a"], {"failures": 1, "detected": 1})
        self.assertEqual(result["b"], result["a"])
        self.assertEqual(result["unflagged"], {"failures": 1, "detected": 0})


class RegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read()
        cls.report = json.loads((ROOT / "results/metrics.json").read_text())
        with (ROOT / "results/predictions.csv").open(encoding="utf-8") as stream:
            cls.rows = list(csv.DictReader(stream))

    def test_rebuild_confusion_matrix_from_published_csv(self):
        self.assertEqual([int(r["udi"]) for r in self.rows], list(range(8001, 10001)))
        np.testing.assert_array_equal([int(r["label"]) for r in self.rows], self.data.y[TEST])
        scores = np.array([float(r["score"]) for r in self.rows])
        final = self.report["models"][-1]
        alerts = scores >= final["threshold"]
        np.testing.assert_array_equal(alerts, [int(r["alert"]) for r in self.rows])
        self.assertEqual(metrics(self.data.y[TEST], scores, final["threshold"]), final["test"])

    def test_changing_test_labels_cannot_change_scores_or_validation_cutoffs(self):
        labels = self.data.y.copy()
        labels[TEST] = 1 - labels[TEST]
        modified = replace(self.data, y=labels, modes=np.zeros_like(self.data.modes))
        report, _, scores = fit(modified)
        for expected, found in zip(self.report["models"], report["models"], strict=True):
            self.assertAlmostEqual(expected["threshold"], found["threshold"], places=7)
            self.assertEqual(expected["validation"], found["validation"])
        np.testing.assert_allclose(scores, [float(r["score"]) for r in self.rows], atol=1e-8)
