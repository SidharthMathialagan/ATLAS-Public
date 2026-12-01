import unittest
from pathlib import Path

from credit_workspace import project, records, scenarios, summarize, union_pacific


class CreditWorkspaceChecks(unittest.TestCase):
    def test_presets_and_missing_metrics(self):
        facts, debt, presets = scenarios()
        expected = (1.61, 1.15, .44, 1.62, 1.16)
        for scenario, value in zip(presets, expected):
            result = summarize(project(scenario, facts, debt))
            self.assertAlmostEqual(result["Coverage proxy"], value, places=2)
        self.assertEqual(presets[-1]["refinance"], 0)
        severe = summarize(project(presets[2], facts, debt))
        self.assertAlmostEqual(severe["Funding shortfall"], 51.1135)
        self.assertEqual(severe["Lowest period-end cash"], 0)
        self.assertEqual(records().set_index("Metric").loc["Eligible borrower cash", "Evidence"], "Missing")
        self.assertEqual(union_pacific()["atlas_ebitda"], 12311)

    def test_refinancing_fees_interest_and_revolver_repayment(self):
        facts, debt, cases = scenarios()
        base = cases[0]
        result = project({**base, "refinance_cost": 25}, facts, debt)
        self.assertEqual(result[2]["refinancing_cost"], 25)
        self.assertAlmostEqual(result[3]["cash_interest_ex_finance_leases"], 202.5)
        debt = {**debt, "principal_weights": (.95, .02, .02, .01)}
        rows = project({**base, "usable_cash": 0, "repay_surplus": True}, facts, debt)
        self.assertGreater(rows[0]["draw"], 0)
        self.assertGreater(rows[1]["revolver_repayment"], 0)
        self.assertGreater(rows[1]["cash_interest_ex_finance_leases"], rows[0]["cash_interest_ex_finance_leases"])

    def test_clean_start_and_borrower_switch(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=30).run()
        app.radio[0].set_value("Credit Intelligence").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.tabs), 6)
        app.selectbox[1].set_value("Severe downside").run()
        self.assertFalse(app.exception)
        self.assertEqual(next(m.value for m in app.metric if m.label == "Peak unmet funding"), "$51m")
        app.selectbox[0].set_value("UNP · Union Pacific").run()
        self.assertFalse(app.exception)
        self.assertTrue(any(h.value == "Extended credit analysis" for h in app.subheader))

    def test_debt_timing_comparison_shares_axis_and_preserves_coverage(self):
        import json
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=30).run()
        app.radio[0].set_value("Credit Intelligence").run()
        app.selectbox[1].set_value("Custom").run()
        domains = []
        for timing, coverage in (("Equal assumed weights", "0.72×"), ("FY2025 cash-flow pattern", "0.09×")):
            next(item for item in app.selectbox if item.label == "Cash timing").set_value(timing).run()
            self.assertFalse(app.exception)
            cards = {metric.label: metric.value for metric in app.metric}
            self.assertEqual(cards["Annual debt-service coverage proxy"], "1.61×")
            self.assertEqual(cards["Coverage through 2026-10-31"], coverage)
            self.assertEqual(cards["Peak unmet funding"], "$0m")
            specs = [json.loads(item.proto.spec) for item in app.get("vega_lite_chart")]
            chart = next(spec for spec in specs if any("xOffset" in layer.get("encoding", {}) for layer in spec.get("layer", [])))
            domains.append(chart["layer"][0]["encoding"]["y"]["scale"]["domain"])
        self.assertEqual(domains[0], domains[1])

    def test_public_preview_is_offline_and_keeps_base_timing_isolated(self):
        from streamlit.testing.v1 import AppTest

        entry = str(Path(__file__).with_name("public_preview.py"))
        preview = AppTest.from_file(entry, default_timeout=30).run()
        self.assertFalse(preview.exception)
        self.assertEqual([item.label for item in preview.selectbox], ["Public credit case", "Credit scenario", "Cash timing"])
        self.assertNotIn("Custom", preview.selectbox[1].options)
        self.assertFalse(preview.text_input)
        preview.selectbox[2].set_value("FY2025 cash-flow pattern").run()
        self.assertFalse(preview.exception)
        metrics = {metric.label: metric.value for metric in preview.metric}
        self.assertEqual(metrics["Annual debt-service coverage proxy"], "1.61×")
        self.assertEqual(metrics["Coverage through 2026-10-31"], "0.09×")
        self.assertEqual(metrics["Peak unmet funding"], "$0m")
        self.assertTrue(preview.get("download_button"))
        fresh = AppTest.from_file(entry, default_timeout=30).run()
        self.assertEqual(fresh.selectbox[2].value, "Equal assumed weights")

    def test_public_historical_cases_and_comparison(self):
        from streamlit.testing.v1 import AppTest

        preview = AppTest.from_file(str(Path(__file__).with_name("public_preview.py")), default_timeout=30).run()
        for choice, expected in (("Walmart · Historical filing", "Walmart"),
                                 ("Verizon · Historical filing", "Verizon"),
                                 ("Walmart and Verizon · Cash comparison", "Cash generation")):
            preview.selectbox[0].set_value(choice).run()
            self.assertFalse(preview.exception)
            self.assertFalse(preview.text_input)
            self.assertTrue(any(expected in heading.value for heading in preview.subheader))
            self.assertTrue(preview.get("download_button"))
