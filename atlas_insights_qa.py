import unittest

from financial_insights import growth, statement_diagnostics
from atlas_report_formatter import executive_pdf_record


class FinancialInsightChecks(unittest.TestCase):
    def test_cash_divergence_and_weaker_margin_on_higher_sales(self):
        latest = {"Revenue": 120e9, "Operating income": 15e9, "Operating margin (%)": 12.5,
                  "Net income": 14e9, "Operating cash flow": 8e9, "Capital expenditure": 2e9}
        prior = {"Revenue": 100e9, "Operating income": 20e9, "Operating margin (%)": 20,
                 "Net income": 12e9, "Operating cash flow": 11e9}
        text = statement_diagnostics(latest, prior)
        for phrase in ("Sales increased while operating profit fell", "profit rose while operating cash flow fell",
                       "$6.00bn", "-7.50 pp"):
            self.assertIn(phrase, text)

    def test_negative_base_and_missing_cash_data(self):
        self.assertIsNone(growth(5, -1))
        text = statement_diagnostics({"Operating income": 8e9}, {"Operating income": -1e9})
        self.assertIn("zero or loss-making base", text)
        self.assertNotIn("free cash flow", text)

    def test_large_growth_and_comparable_sequential_growth(self):
        text = statement_diagnostics({"Revenue": 11031e6}, {"Revenue": 2308e6},
                                     {"Revenue": 8965e6}, {"start": "2026-04-04", "end": "2026-07-03"},
                                     {"Revenue": 1901e6})
        for phrase in ("+23.0%", "+371.6%", "+377.9%"):
            self.assertIn(phrase, text)

    def test_executive_brief_condenses_unavailable_sections(self):
        raw = """# ATLAS
Generated for first event trading day 2025-10-14
## Executive research summary
### Market reaction
The stock fell.
### Operating resilience
Unavailable. Bank risk requires different measures.
"""
        brief = executive_pdf_record(raw)
        self.assertNotIn("### Operating resilience", brief)
        self.assertIn("Operating resilience unavailable.", brief)
        self.assertIn("The stock fell.", brief)
