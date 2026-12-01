import unittest
from pathlib import Path

from credit_reverse import CASH_TOL, calculate, clearance, matrix, scan, stressed, study, without_refinancing
from credit_workspace import scenarios


class ReverseStressChecks(unittest.TestCase):
    def setUp(self):
        self.facts, self.schedule, (self.base, *_) = scenarios()

    def test_scan_detects_recovery_and_refines_first_crossing(self):
        result = scan(lambda x: (x - 1.01) * (x - 2) * (3 - x), 4)
        self.assertEqual(result["transitions"], 2)
        self.assertTrue(result["recovery"])
        self.assertTrue(result["non_monotonic"])
        self.assertLessEqual(result["low"], 1.01)
        self.assertGreater(result["high"], 1.01)
        self.assertLess(result["high"] - result["low"], .00001)
        self.assertEqual(scan(lambda _: None, 4)["status"], "Unavailable at starting scenario")
        self.assertEqual(scan(lambda _: 1, 4)["status"], "Outside tested range")

    def test_calculations_and_periods(self):
        results, _ = study(self.base, self.facts, self.schedule, "revenue")
        self.assertEqual(results["period"]["status"], "Already breached")
        self.assertEqual(results["period"]["period"], "2026-10-31")
        self.assertAlmostEqual(results["annual"]["high"], 30.48047, places=4)
        self.assertEqual(results["funding"]["status"], "Outside tested range")
        april, _ = study(self.base, self.facts, self.schedule, "revenue", period="2026-04-30")
        self.assertNotEqual(april["period"]["status"], "Already breached")

    def test_bridge_reconciles_below_and_above_crossings(self):
        for case in (self.base, without_refinancing(self.base)):
            for variable in ("revenue", "margin", "wc"):
                findings, _ = study(case, self.facts, self.schedule, variable)
                for threshold, found in findings.items():
                    if found["status"] != "Crossing bracketed":
                        continue
                    for boundary, should_breach in (("low", False), ("high", True)):
                        inputs = stressed(case, variable, found[boundary])
                        result = calculate(inputs, self.facts, self.schedule)
                        distance, _ = clearance(result, inputs, threshold, 1, "First affected period")
                        self.assertEqual(distance < 0, should_breach)
                        self.independent_bridge(inputs, result)

    def independent_bridge(self, case, result):
        # Independent cash waterfall for fixed base principal timing, no voluntary repayments.
        annual_cash = 7311 + 633 + 5222 * case["revenue_change"] + 147642 * (1 + case["revenue_change"]) * case["margin_change_pp"] / 100
        cash, draw_balance, gap = case["usable_cash"], 0, 0
        for i, (r, principal_fraction) in enumerate(zip(result["rows"], (.05, .05, .85, .05))):
            flow = (annual_cash * case.get("cfo_weights", (.25,) * 4)[i]
                    - case["capex"] * case.get("capex_weights", (.25,) * 4)[i] - case["wc_use"] / 4)
            interest = (735 + draw_balance * case["draw_coupon"]
                        + (case["refinance"] * case["refinance_coupon"] if i == 3 else 0)) / 4
            service = 1366 * principal_fraction + 482 / 4 + interest
            pre_finance = cash - gap + flow - service - case["dividends"] / 4
            refinance = case["refinance"] if i == 2 else 0
            draw = min(case["accessible_revolver"] - draw_balance,
                       max(0, case["minimum_cash"] - pre_finance - refinance))
            closing = pre_finance + refinance + draw
            draw_balance += draw
            cash, gap = max(0, closing), max(0, -closing)
            for key, value in (("cfads_proxy", flow), ("scheduled_service_including_draw_interest", service),
                               ("pre_financing_cash", pre_finance), ("closing_cash", closing), ("draw", draw),
                               ("remaining_accessible_commitment", case["accessible_revolver"] - draw_balance),
                               ("funding_shortfall", gap)):
                self.assertAlmostEqual(r[key], value, places=7)

    def test_historical_financing_and_negative_cash_generation(self):
        historical = {**self.base, "cfo_weights": tuple(x / 7311 for x in (2149, 1539, 970, 2653)),
                      "capex_weights": tuple(x / 3855 for x in (1044, 924, 941, 946))}
        for case, expected in ((self.base, 4.4176), (historical, 4.41553),
                               (without_refinancing(self.base), 3.60293),
                               (without_refinancing(historical), 3.60076)):
            for variable in ("revenue", "margin", "wc"):
                result, _ = study(case, self.facts, self.schedule, variable)
                for threshold in result.values():
                    if threshold["status"] == "Crossing bracketed":
                        self.independent_bridge(threshold["inputs"], threshold["result"])
                        self.independent_bridge(stressed(case, variable, threshold["low"]), threshold["passing"])
                if variable == "margin":
                    self.assertAlmostEqual(result["funding"]["high"], expected, places=4)
                    self.assertGreater(result["funding"]["result"]["funding"], CASH_TOL)
        empty = {**self.base, "accessible_revolver": 0}
        result, _ = study(empty, self.facts, self.schedule, "margin")
        self.assertEqual(result["capacity"]["status"], "Unavailable at starting scenario")
        self.assertLess(calculate(stressed(self.base, "wc", 12000), self.facts, self.schedule)["cfads"], 0)
        empty_debt = {**self.schedule, "debt_principal": 0, "debt_interest": 0, "finance_lease_gross": 0}
        self.assertIsNone(calculate(without_refinancing(self.base), self.facts, empty_debt)["annual"])

    def test_combination_and_bounds(self):
        cells = matrix(self.base, self.facts, self.schedule, "revenue", "margin", 20, 3, 1, "Weakest period")
        self.assertEqual(len(cells), 49)
        self.assertAlmostEqual(cells[0]["annual"], 1.6117767)
        self.assertLess(cells[-1]["annual"], 1)
        self.assertIn("Annual coverage below target", cells[-1]["flags"])
        with self.assertRaises(ValueError):
            stressed(self.base, "proceeds", 1251)

    def test_preview_controls_and_exports(self):
        from streamlit.testing.v1 import AppTest

        entry = str(Path(__file__).with_name("public_preview.py"))
        first = AppTest.from_file(entry, default_timeout=30).run()
        first.checkbox(key="credit_reverse_open").set_value(True).run()
        self.assertFalse(first.exception)
        self.assertTrue(any("Annual coverage below target" in x.value for x in first.info))
        self.assertTrue(any("reverse stress report (PDF)" in x.proto.label for x in first.get("download_button")))
        second = AppTest.from_file(entry, default_timeout=30).run()
        self.assertFalse(second.checkbox(key="credit_reverse_open").value)
