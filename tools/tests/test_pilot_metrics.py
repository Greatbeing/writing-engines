#!/usr/bin/env python3
"""Regression tests for the privacy-minimized commercial pilot metrics tool."""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from pilot_metrics import (  # noqa: E402
    PilotDataError,
    analyze,
    bootstrap_mean_ci,
    load_pairs,
    render_report,
)


HEADER = "pair_id,condition,minutes,accepted,revisions,factual_errors,quality_score\n"
GOOD_ROWS = (
    "p1,baseline,30,0,2,1,3\n"
    "p1,workflow,20,1,1,0,4\n"
    "p2,baseline,10,1,0,0,4\n"
    "p2,workflow,12,1,0,0,5\n"
)


class PilotMetricsTests(unittest.TestCase):
    def read_csv(self, text):
        tmp = tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", delete=False)
        try:
            tmp.write(text)
            tmp.close()
            return load_pairs(Path(tmp.name))
        finally:
            Path(tmp.name).unlink(missing_ok=True)

    def test_summaries_and_paired_metrics(self):
        pairs = self.read_csv(HEADER + GOOD_ROWS)
        result = analyze(pairs, bootstrap_iterations=300)
        self.assertEqual(result["n_pairs"], 2)
        self.assertAlmostEqual(result["arms"]["baseline"]["acceptance_rate"], 0.5)
        self.assertAlmostEqual(result["arms"]["workflow"]["acceptance_rate"], 1.0)
        self.assertEqual(result["arms"]["baseline"]["valid_accepted"], 1)
        self.assertEqual(result["arms"]["workflow"]["valid_accepted"], 2)
        self.assertAlmostEqual(result["valid_output_throughput_ratio"], 2.5)
        self.assertEqual((result["time_saving_wins"], result["time_saving_losses"]), (1, 1))

    def test_bootstrap_is_reproducible(self):
        values = [0.1, -0.2, 0.3, 0.05]
        self.assertEqual(bootstrap_mean_ci(values, seed=17, iterations=500),
                         bootstrap_mean_ci(values, seed=17, iterations=500))

    def test_incomplete_pair_fails_instead_of_silently_dropping_data(self):
        with self.assertRaisesRegex(PilotDataError, "incomplete"):
            self.read_csv(HEADER + "p1,baseline,10,1,0,0,4\n")

    def test_duplicate_condition_fails(self):
        text = HEADER + "p1,baseline,10,1,0,0,4\np1,baseline,11,1,0,0,4\n"
        with self.assertRaisesRegex(PilotDataError, "duplicate"):
            self.read_csv(text)

    def test_schema_rejects_free_text_columns(self):
        text = "pair_id,condition,minutes,accepted,revisions,factual_errors,quality_score,customer_text\n"
        with self.assertRaisesRegex(PilotDataError, "header must be exactly"):
            self.read_csv(text + "p1,baseline,10,1,0,0,4,secret\n")

    def test_numeric_ranges_are_checked(self):
        text = HEADER + "p1,baseline,0,1,0,0,4\np1,workflow,10,1,0,0,4\n"
        with self.assertRaisesRegex(PilotDataError, "minutes must be greater than zero"):
            self.read_csv(text)

    def test_report_marks_small_samples_as_exploratory(self):
        result = analyze(self.read_csv(HEADER + GOOD_ROWS), bootstrap_iterations=300)
        report = render_report(result, source_name="pilot.csv")
        self.assertIn("fewer than 20 matched pairs", report)
        self.assertIn("does not establish causality", report)
        self.assertIn("2.50×", report)

    def test_zero_baseline_throughput_ratio_is_undefined(self):
        rows = (
            "p1,baseline,10,0,1,1,2\n"
            "p1,workflow,10,0,0,0,4\n"
        )
        result = analyze(self.read_csv(HEADER + rows), bootstrap_iterations=300)
        self.assertIsNone(result["valid_output_throughput_ratio"])
        self.assertIn("undefined", render_report(result))


if __name__ == "__main__":
    unittest.main(verbosity=2)
