"""ATLAS benchmark-comparison regression checks. Run: python atlas_benchmark_qa.py"""
import unittest

import numpy as np
import pandas as pd

from atlas_benchmark_sensitivity import compare_benchmarks, benchmark_interpretation
from atlas_report_formatter import executive_brief, polish_report
from market_sessions import us_schedule
from event_engine import run_event_study


class BenchmarkChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(1729)
        dates = us_schedule(2025).index[us_schedule(2025).index.year >= 2024][:310]
        base = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.008, len(dates))))
        tick = 150 * np.exp(np.cumsum(rng.normal(0.0007, 0.017, len(dates))))
        tick[249:] *= 0.85
        cls.series = {
            "NVDA": pd.Series(tick, index=dates),
            "QQQ": pd.Series(base, index=dates),
            "SPY": pd.Series(200 * np.exp(np.cumsum(rng.normal(0.0003, 0.006, len(dates)))), index=dates),
            "SOXX": pd.Series(75 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, len(dates)))), index=dates),
        }
        cls.event = dates[249]

    def test_three_model_rows(self):
        result = compare_benchmarks(self.series, "NVDA", self.event)
        self.assertEqual(list(result["table"].index), ["QQQ", "SPY", "SOXX"])
        self.assertEqual(result["window"], 3)
        self.assertEqual(result["lookback"], 150)
        self.assertEqual(result["gap"], 20)

    def test_same_model_as_original_engine(self):
        result = compare_benchmarks(self.series, "NVDA", self.event)
        for symbol in ("QQQ", "SPY", "SOXX"):
            expected = run_event_study(pd.concat([self.series["NVDA"].rename("NVDA"),
                                                  self.series[symbol].rename(symbol)], axis=1),
                                       "NVDA", symbol, self.event)
            self.assertAlmostEqual(result["table"].loc[symbol, "Beta"], expected["beta"], 12)
            self.assertAlmostEqual(result["table"].loc[symbol, "3-day CAR (pp)"], expected["car_pp"], 12)
            self.assertEqual(result["table"].loc[symbol, "Historical windows ≤ CAR"], expected["lower_count"])

    def test_shared_date_alignment(self):
        shifted = dict(self.series)
        missing = self.series["SPY"].index[120]
        shifted["SPY"] = self.series["SPY"].drop(missing)
        out = compare_benchmarks(shifted, "NVDA", self.event)
        self.assertEqual(out["excluded_historical_returns"], 2)
        self.assertEqual(len(out["daily_abnormal"]), 3)
        self.assertEqual(out["table"]["Historical windows total"].nunique(), 1)

    def test_partial_availability(self):
        out = compare_benchmarks({"NVDA": self.series["NVDA"], "SOXX": self.series["SOXX"]},
                                 "NVDA", self.event)
        self.assertEqual(list(out["table"].index), ["SOXX"])

    def test_no_benchmark_rejected(self):
        with self.assertRaisesRegex(ValueError, "at least one"):
            compare_benchmarks({"NVDA": self.series["NVDA"]}, "NVDA", self.event)

    def test_bad_event_date_rejected(self):
        with self.assertRaisesRegex(ValueError, "Event date"):
            compare_benchmarks(self.series, "NVDA", "2024-01-06")

    def test_nonpositive_closes_rejected(self):
        corrupt = dict(self.series)
        corrupt["SPY"] = corrupt["SPY"].copy()
        corrupt["SPY"].loc[self.event] = 0
        with self.assertRaisesRegex(ValueError, "nonpositive"):
            compare_benchmarks(corrupt, "NVDA", self.event)

    def test_explanation_not_statistical_inference(self):
        msg = benchmark_interpretation(compare_benchmarks(self.series, "NVDA", self.event))
        self.assertIn("not p-values", msg)
        self.assertIn("does not isolate", msg)

    def test_report_formatter_keeps_benchmark_section(self):
        raw = '''# ATLAS | NVDA Integrated Research Report

Generated for first event trading day 2026-11-18 · filing cutoff 2026-11-20

## Executive research summary

### Market reaction
A descriptive event study.

## Market intelligence

CAR: -10.25

## Benchmark sensitivity

| Benchmark | Three-day CAR |
| --- | ---: |
| QQQ | -10.25 pp |

**Interpretation:** Negative CAR across all available benchmarks. Not causal.

## Publication and model limitations

Check confounders.
'''
        polished = polish_report(raw)
        brief = executive_brief(raw)
        self.assertIn("## Benchmark sensitivity", polished)
        self.assertIn("| QQQ | -10.25 pp |", polished)
        self.assertIn("### Benchmark sensitivity", brief)
        self.assertIn("Not causal", brief)


if __name__ == "__main__":
    unittest.main(verbosity=2)
