import unittest
from pathlib import Path

from bank_risk_workspace import earnings_sensitivity, jpm_case


class BankRiskTests(unittest.TestCase):
    def test_timing_and_earnings_reconciliation(self):
        with self.assertRaises(ValueError):
            jpm_case("2026-10-12")
        data, sources = jpm_case("2026-10-13")
        current = data["2026-09-30"]
        self.assertEqual(current["Managed pre-provision earnings proxy (USDm)"], 23612)
        self.assertAlmostEqual(current["Managed efficiency ratio (calculated, %)"], 27295 / 50907 * 100)
        self.assertEqual(current["Estimated standardized CET1 ratio (%)"], 13.9)
        self.assertEqual(set(sources["Filed"]), {"2026-10-13"})

    def test_conditional_earnings_sensitivity_and_ui(self):
        from streamlit.testing.v1 import AppTest

        outcome = earnings_sensitivity(50907, 27295, 2743, 27100, nii_decline=10,
                                       other_income_loss=0, funding_cost=0, extra_provision=1000, other_cost=0)
        self.assertEqual(outcome["Earnings proxy after provisions (USDm)"], 17159)
        self.assertFalse(any("CET1" in key for key in outcome))
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=30).run()
        app.radio[0].set_value("Credit Intelligence").run()
        app.selectbox[0].set_value("JPM · Bank Risk Intelligence").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Bank Risk Intelligence" in x.value for x in app.subheader))
        self.assertTrue(app.get("download_button"))
