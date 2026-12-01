import unittest
from pathlib import Path

from bank_financials import bank_interpretation, empty_financial_record, issuer_type
from research_engine import executive_summary, market_explanation, plain_english_readouts
from risk_engine import apply_supplements

ROOT = Path(__file__).resolve().parent


class BankInterpretationChecks(unittest.TestCase):
    def test_classification(self):
        self.assertEqual(issuer_type("WFC"), "Bank")
        self.assertEqual(issuer_type("NEW", {"sic": 6022}), "Bank")
        self.assertEqual(issuer_type("NEW", {"sic": 6331}), "Other financial institution")
        self.assertEqual(issuer_type("NVDA", {"sic": 3674}), "Non-financial company")
        self.assertEqual(issuer_type("NEW"), "Unclassified")

    def test_verified_release_obeys_cutoff(self):
        for cutoff, eligible in (("2026-10-12", False), ("2026-10-13", True)):
            result = apply_supplements(empty_financial_record("JPM", cutoff), ROOT / "verified_financials.csv")
            self.assertEqual(not result["table"].empty, eligible)
        row = result["table"].loc["Earnings release / Latest"]
        prior = result["table"].loc["Earnings release / Prior year"]
        text = bank_interpretation(row, prior, "Bank")
        self.assertIn("larger share of managed revenue", text)
        self.assertIn("provision for credit losses", text)

    def test_reported_negative_bank_cash_flow_never_triggers_industrial_diagnostics(self):
        text = bank_interpretation({"Operating cash flow": -147.78e9}, {}, "Bank")
        self.assertIn("147.78bn", text)
        self.assertNotIn("customer collections", text)
        self.assertNotIn("inventory", text)

    def test_education_and_positive_car(self):
        study = {"car_pp": .87, "lower_count": 100, "historical_windows": 148, "window": 3}
        returns = {"JPM": .37, "SPY": -.81}
        advice = market_explanation("JPM", "SPY", returns, study)
        self.assertIn("away from the extremes", advice)
        self.assertIn("100 of 148", advice)
        guide = plain_english_readouts("JPM", "SPY", returns, study, None, None, None)
        self.assertIn("R²", guide["Market reaction"])
        self.assertNotIn("100", guide["Market reaction"])
        self.assertIn("CET1", guide["Corporate fundamentals"])
