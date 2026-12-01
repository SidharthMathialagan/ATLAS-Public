"""ATLAS Release 01: offline regression and calculation checks.

Run from the ATLAS project folder: python atlas_qa.py
No network calls, SEC credentials, or market downloads are used.
These checks are NOT independent verification of the source data.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import platform
import sys
import time
import unittest

import numpy as np
import pandas as pd

from market_sessions import us_schedule
from event_engine import run_event_study
from financial_engine import extract_financials
from risk_engine import make_baseline, reverse_stress, stress
from scenario_engine import build_scenarios
from valuation_engine import bridge
from research_engine import executive_summary, summary_markdown

PROJECT = Path(__file__).resolve().parent
REPORTS = PROJECT / 'reports'
BASELINE = pd.Series({
    'Revenue': 115.844e9,
    'Gross profit': 86.676e9,
    'Operating income': 77.520e9,
    'Interest expense': float('nan'),
})


def sample_prices():
    """Synthetic repeatable price series; not historical market data."""
    size = 300
    ix = us_schedule(2026).index[us_schedule(2026).index.year >= 2025][:size]
    t = np.arange(size)
    market_returns = 0.0004 + 0.009 * np.sin(t * 0.21)
    stock_returns = 0.0003 + 1.25 * market_returns + 0.002 * np.cos(t * 0.37)
    stock_returns[270:273] -= 0.035  # Known synthetic negative event shock
    qqq = 100 * np.cumprod(1 + market_returns)
    nvda = 120 * np.cumprod(1 + stock_returns)
    return pd.DataFrame({'NVDA': nvda, 'QQQ': qqq}, index=ix), ix[270]


class ATLASChecks(unittest.TestCase):
    def test_01_stress_no_shock_matches_baseline(self):
        base = make_baseline(BASELINE)
        actual = stress(base, 0, 0, 0)
        self.assertAlmostEqual(actual['Revenue'], BASELINE['Revenue'], delta=0.01)
        self.assertAlmostEqual(actual['Gross profit'], BASELINE['Gross profit'], delta=0.01)
        self.assertAlmostEqual(actual['Operating income'], BASELINE['Operating income'], delta=0.01)

    def test_02_moderate_scenario_independently_calculated(self):
        base = make_baseline(BASELINE)
        got = stress(base, 20, 5, 0)
        expected_revenue = 115.844e9 * 0.80
        expected_gross = expected_revenue * (86.676 / 115.844 - 0.05)
        expected_ebit = expected_gross - (86.676e9 - 77.520e9)
        self.assertAlmostEqual(got['Revenue'], expected_revenue, delta=0.1)
        self.assertAlmostEqual(got['Operating income'], expected_ebit, delta=0.1)
        self.assertIsNone(got['Interest coverage (x)'])

    def test_03_reverse_break_even_reconciles(self):
        base = make_baseline(BASELINE)
        result = reverse_stress(base, compression_pp=5, variable_opex_pct=0)
        self.assertEqual(result['status'], 'Threshold reached')
        self.assertAlmostEqual(result['decline_pct'], 88.68, delta=0.02)
        at_threshold = stress(base, result['decline_pct'], 5, 0)
        self.assertAlmostEqual(at_threshold['Operating income'], 0.0, delta=1.0)

    def test_04_opex_flexing_increases_resilience(self):
        base = make_baseline(BASELINE)
        fixed = stress(base, 50, 5, 0)
        variable = stress(base, 50, 5, 60)
        self.assertGreater(variable['Operating income'], fixed['Operating income'])

    def test_05_interest_is_not_invented(self):
        base = make_baseline(BASELINE)
        out = stress(base, 20, 5, 0)
        self.assertIsNone(out['Interest expense'])
        self.assertIsNone(out['Interest coverage (x)'])
        with_interest = dict(base, interest=250e6)
        out2 = stress(with_interest, 20, 5, 0, incremental_interest=50e6)
        self.assertAlmostEqual(out2['Interest coverage (x)'], out2['Operating income'] / 300e6)

    def test_06_scenario_table_and_matrix_reconcile(self):
        base = make_baseline(BASELINE)
        table, matrix, curve = build_scenarios(base, 20, 5, 0)
        target = stress(base, 20, 5, 0)['Operating income']
        self.assertAlmostEqual(table.loc['Moderate', 'Operating income'], target)
        self.assertAlmostEqual(table.loc['Selected stress', 'Operating income'], target)
        self.assertAlmostEqual(matrix.loc[5, 20], target)
        self.assertAlmostEqual(curve.loc[20, 'Operating income'], target)
        self.assertLess(matrix.loc[5, 90], 0)
        self.assertGreater(matrix.loc[5, 80], 0)

    def test_07_scenario_profit_declines_with_stronger_shock(self):
        base = make_baseline(BASELINE)
        table, _, _ = build_scenarios(base, 20, 5, 0)
        ordered = table.loc[['Baseline','Mild','Moderate','Severe','Extreme'],'Operating income'].tolist()
        self.assertTrue(all(a > b for a, b in zip(ordered, ordered[1:])))

    def test_08_valuation_bridge_exact_reconciliation(self):
        b = bridge(155.46, 125.53, 7.91, 9.31)
        self.assertAlmostEqual(b['earnings_effect_pp'] + b['multiple_effect_pp'], b['price_change_pct'], places=10)
        self.assertAlmostEqual(b['earnings_effect_usd'] + b['multiple_effect_usd'], 125.53 - 155.46, places=10)
        self.assertGreater(b['eps_change_pct'], 0)
        self.assertLess(b['multiple_change_pct'], 0)

    def test_09_valuation_rejects_invalid_eps(self):
        with self.assertRaises(ValueError):
            bridge(100, 90, 0, 4)

    def test_10_event_market_model_reacts_to_known_shock(self):
        prices, event = sample_prices()
        result = run_event_study(prices, 'NVDA', 'QQQ', event, lookback=150, gap=20, window=3)
        self.assertEqual(len(result['daily_results']), 3)
        self.assertAlmostEqual(result['beta'], 1.25, delta=0.12)
        self.assertLess(result['car_pp'], -8)
        self.assertEqual(result['lower_count'], 0)
        self.assertEqual(result['historical_windows'], 148)

    def test_11_event_study_rejects_invalid_parameters(self):
        prices, event = sample_prices()
        with self.assertRaises(ValueError):
            run_event_study(prices, 'NVDA', 'NVDA', event)

    def test_12_sec_filing_cutoff_blocks_future_year(self):
        rows = [
            dict(start='2024-01-29', end='2025-01-26', filed='2026-02-25', val=100.0, form='10-K', accn='0000000001-26-000001'),
            dict(start='2025-01-27', end='2026-01-25', filed='2026-02-25', val=140.0, form='10-K', accn='0000000001-26-000001'),
            dict(start='2026-01-26', end='2027-01-24', filed='2027-02-25', val=250.0, form='10-K', accn='0000000001-27-000001'),
        ]
        obj = {'cik': 1, 'entityName': 'Synthetic Test Company', 'facts': {'us-gaap': {
            'RevenueFromContractWithCustomerExcludingAssessedTax': {'units': {'USD': rows}}
        }}}
        report = extract_financials(obj, '2026-11-20')
        self.assertAlmostEqual(report['table'].loc['Annual / Latest', 'Revenue'], 140)
        self.assertAlmostEqual(report['table'].loc['Annual / Prior year', 'Revenue'], 100)
        self.assertTrue((report['sources']['Filed'] <= '2026-11-20').all())

    def test_13_summary_distinguishes_missing_data(self):
        _, event = sample_prices()
        out = executive_summary(
            'NVDA', 'QQQ', str(event.date()), str((event + pd.offsets.BDay(2)).date()),
            {'NVDA': -18.00, 'QQQ': -6.50},
            {'car_pp': -10.25, 'beta': 1.10, 'r_squared': 0.40,
             'lower_count': 0, 'historical_windows': 148},
            financials=None, valuation=None, risk=None,
            financial_error='No eligible filing facts', valuation_error='No EPS data',
        )
        report = summary_markdown(out)
        self.assertIn('-10.25', report)
        self.assertIn('No eligible filing facts', report)
        self.assertIn('No EPS data', report)
        self.assertIn('Formal significance', report)

    def test_14_python_sources_compile(self):
        required = [
            'app.py','event_engine.py','financial_engine.py','risk_engine.py',
            'valuation_engine.py','scenario_engine.py','research_engine.py'
        ]
        for name in required:
            with self.subTest(file=name):
                source = (PROJECT / name).read_text(encoding='utf-8')
                compile(source, str(PROJECT/name), 'exec')


if __name__ == '__main__':
    begun = time.perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ATLASChecks)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    elapsed = time.perf_counter() - begun
    REPORTS.mkdir(exist_ok=True)
    status = {
        'suite': 'ATLAS offline regression tests',
        'tests_run': result.testsRun,
        'passed': result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
        'failed': len(result.failures),
        'errors': len(result.errors),
        'skipped': len(result.skipped),
        'elapsed_seconds': round(elapsed, 3),
        'python': platform.python_version(),
        'note': 'Synthetic/offline regression checks only; not independent validation of live SEC or Yahoo data or event causation.',
        'failure_details': [
            {'test': str(test), 'traceback': detail[-1200:]}
            for test, detail in (result.failures + result.errors)
        ],
    }
    dest = REPORTS/'atlas_qa_results.json'
    dest.write_text(json.dumps(status, indent=2), encoding='utf-8')
    print(f'\nATLAS QA: {status["passed"]}/{status["tests_run"]} passed in {elapsed:.2f}s')
    print(f'Results saved to: {dest.relative_to(PROJECT)}')
    sys.exit(0 if result.wasSuccessful() else 1)
