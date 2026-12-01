"""ATLAS v1.1 combined reporting and UI checks. No web access or SEC credentials needed.

Run with: python atlas_report_qa.py
"""
import unittest
import ast
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

from atlas_report_formatter import polish_report, executive_brief
from research_engine import executive_summary
import pandas as pd


ROOT = Path(__file__).resolve().parent


ARCHIVED_REPORT = ROOT / "sample_original_nvda.md"
ARCHIVE_ONLY = unittest.skipUnless(ARCHIVED_REPORT.is_file(), "Private archived report is unavailable")


class AtlasReportChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = ARCHIVED_REPORT.read_text(encoding="utf-8") if ARCHIVED_REPORT.is_file() else ""
        if not cls.raw:
            return
        cls.polished = polish_report(cls.raw)
        cls.brief = executive_brief(cls.raw)

    @ARCHIVE_ONLY
    def test_report_avoids_solver_status_as_breach(self):
        self.assertNotIn('(Threshold reached)', self.polished)
        self.assertNotIn('(Threshold reached)', self.brief)
        self.assertIn('58.68 percentage points BELOW', self.polished)
        self.assertIn('58.68 percentage points below', self.brief)

    @ARCHIVE_ONLY
    def test_interest_input_distinguished_from_expense(self):
        self.assertIn('**Additional interest assumption (selected period):** $0.00', self.polished)
        self.assertIn('$0.00 (input only)', self.polished)
        self.assertIn('actual interest expense for this period was unavailable', self.polished)
        self.assertIn('Total interest expense and coverage remain unavailable, not zero', self.polished)

    @ARCHIVE_ONLY
    def test_original_data_and_sources_preserved(self):
        self.assertIn('$215.94bn', self.polished)
        self.assertIn('Three-day CAR', self.polished)
        self.assertIn('QQQ', self.polished)
        self.assertIn('q3fy27pr.htm', self.polished)
        self.assertIn('000104581026000075', self.polished)
        self.assertIn('2026-11-17', self.polished)
        self.assertGreaterEqual(self.polished.count('Before event EPS'), 4)
        self.assertGreaterEqual(self.polished.count('After event EPS'), 4)

    @ARCHIVE_ONLY
    def test_threshold_beyond_selected_stress(self):
        changed = self.raw.replace('Shock: 30% revenue reduction', 'Shock: 95% revenue reduction')
        changed = changed.replace('Under a 30% revenue decline', 'Under a 95% revenue decline')
        out = polish_report(changed)
        self.assertIn('BEYOND the modelled threshold', out)

    @ARCHIVE_ONLY
    def test_optional_coverage_threshold_preserved(self):
        added = self.raw.replace(
            '### Scenarios (original USD, ratios and percentages)',
            "Coverage threshold 2.0x: {'status': 'Threshold reached', 'decline_pct': 60.0}\n\n"
            '### Scenarios (original USD, ratios and percentages)')
        out = polish_report(added)
        self.assertIn('60.00% decline from baseline revenue', out)
        self.assertIn('30.00 percentage points BELOW', out)

    @ARCHIVE_ONLY
    def test_available_interest_kept_separate(self):
        changed = self.raw.replace(
            '- Interest expense: baseline None; selected stress None',
            '- Interest expense: baseline 100000000; selected stress 100000000')
        changed = changed.replace('Incremental interest (USD)=None', 'Incremental interest (USD)=0.0')
        changed = changed.replace('Interest expense=None', 'Interest expense=100000000.0')
        out = polish_report(changed)
        self.assertIn('$100.00m', out)
        self.assertNotIn('actual interest expense for this period was unavailable', out)

    def test_synthetic_report_preserves_evidence_and_threshold(self):
        raw = (
            "# ATLAS · Synthetic issuer\n\n## Executive research summary\nSynthetic inputs for regression checks.\n\n"
            "## Corporate financial intelligence\n"
            "### Annual / Latest · 2025-01-01 to 2025-12-31 · 10-K filed 2026-02-01\n"
            "- Revenue: 120000000\n\n"
            "## Operating stress and scenario sensitivities\n"
            "Shock: 20% revenue reduction, 5.0 pp margin compression, 0% variable expense share.\n"
            "Additional period interest: USD 0.\n"
            "### Baseline vs selected stress\n"
            "- Interest expense: baseline None; selected stress None\n"
            "Operating break-even reverse test: {'status': 'Threshold reached', 'decline_pct': 60.0}\n"
        )
        output = polish_report(raw)
        self.assertIn("$120.00m", output)
        self.assertIn("40.00 percentage points BELOW", output)
        self.assertNotIn("(Threshold reached)", output)

    def test_summary_engine_uses_selected_scenario(self):
        risk = {
            'base': {'Operating income': 77.52e9},
            'shocked': {'Operating income': 55.55e9, 'Interest coverage (x)': None},
            'breakeven': {'status': 'Threshold reached', 'decline_pct': 88.68},
            'period': {'start': '2026-07-27', 'end': '2026-10-25'},
            'selected': 'Earnings release / Latest',
            'decline': 20, 'compression': 5, 'variable': 0,
            'scenarios': pd.DataFrame({'Operating income': [22.6e9]}, index=['Extreme']),
            'incremental_interest': 0,
        }
        result = dict(executive_summary(
            'NVDA', 'QQQ', '2026-11-18', '2026-11-20',
            {'NVDA': -18.00, 'QQQ': -6.50},
            {'car_pp': -10.25, 'beta': 1.10, 'r_squared': .40,
             'lower_count': 0, 'historical_windows': 148},
            risk=risk))
        self.assertIn('leaves the business with an operating profit', result['Operating resilience'])
        self.assertIn('68.68 percentage points below', result['Operating resilience'])
        self.assertNotIn('Threshold reached', result['Operating resilience'])

    def test_explanations_follow_financial_results(self):
        from research_engine import fundamentals_explanation, valuation_explanation, operating_explanation
        from valuation_engine import bridge

        text = fundamentals_explanation(
            {"Revenue": 120, "Operating margin (%)": -5},
            {"Revenue": 100, "Operating margin (%)": 10},
        )
        self.assertIn("Sales grew", text)
        self.assertIn("lost about $5.00", text)
        self.assertIn("incomplete coverage", text)
        text = valuation_explanation(bridge(100, 80, 4, 5))
        self.assertIn("rose", text)
        self.assertIn("traded at less per dollar", text)
        self.assertIn("price paid per dollar of earnings had the larger effect", text)
        text = operating_explanation({"shocked": {"Operating income": 5}, "base": {"Operating income": 10},
                                      "decline": 20, "compression": 5, "variable": 0}, 0.5)
        self.assertIn("leaves the business with an operating profit", text)
        self.assertIn("earnings fall short of interest expense", text)

    @ARCHIVE_ONLY
    def test_20_percent_legacy_input(self):
        text = self.raw.replace('Shock: 30% revenue reduction', 'Shock: 20% revenue reduction')
        text = text.replace('Under a 30% revenue decline', 'Under a 20% revenue decline')
        out = polish_report(text)
        self.assertIn('68.68 percentage points BELOW', out)



    def test_terminal_theme_present(self):
        config_path = ROOT / '.streamlit' / 'config.toml'
        with config_path.open('rb') as f:
            config = tomllib.load(f)
        self.assertEqual(config['theme']['base'], 'dark')
        self.assertEqual(config['theme']['backgroundColor'], '#080F18')

    def test_terminal_components_present(self):
        content = (ROOT / 'atlas_terminal_ui.py').read_text(encoding='utf-8')
        for component in ('atlas-hero', 'atlas-casebar', 'atlas-kpi', 'atlas-section',
                          'market_chart', 'contribution_chart', 'scenario_chart', 'headroom_chart'):
            self.assertIn(component, content)
        self.assertIn('padding-top:6.25rem', content)

    def test_dashboard_uses_reports_and_terminal(self):
        module = ast.parse((ROOT / 'app.py').read_text(encoding='utf-8'))
        module_names = [node.module for node in module.body if isinstance(node, ast.ImportFrom)]
        self.assertIn('atlas_report_formatter', module_names)
        self.assertIn('atlas_terminal_ui', module_names)
        app = (ROOT / 'app.py').read_text(encoding='utf-8')
        self.assertIn('polish_report(report)', app)
        self.assertIn('executive_brief(report)', app)
        self.assertIn('casebar(ticker, benchmark', app)


if __name__ == '__main__':
    unittest.main(verbosity=2)
