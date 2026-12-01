import unittest
from pathlib import Path

from credit_operating import fixed_cost_projection
from credit_reverse import study
from credit_workspace import project, scenarios, summarize


class OperatingCostTests(unittest.TestCase):
    def setUp(self):
        self.facts, self.schedule, presets = scenarios()
        self.base = {**presets[0], "fixed_operating_cost_share": .30}
        self.hist = {**self.base, "revenue_change": 0, "margin_change_pp": 0}

    def test_history_calibration_and_break_even(self):
        r = fixed_cost_projection(self.facts, self.hist)
        self.assertAlmostEqual(r["ebitda"], 5222)
        self.assertAlmostEqual(r["pre_interest_cfo"], 7944)
        self.assertAlmostEqual(r["fixed_cost"], 42726)
        break_even_growth = r["ebitda_break_even"] / self.facts["sales"] - 1
        at_break_even = fixed_cost_projection(self.facts, {**self.hist, "revenue_change": break_even_growth})
        self.assertAlmostEqual(at_break_even["ebitda"], 0)
        self.assertGreater(r["ebit_break_even"], r["ebitda_break_even"])

    def test_negative_ebitda_does_not_reverse_positive_contribution(self):
        shallow = {**self.hist, "revenue_change": -.2, "margin_change_pp": -4}
        deep = {**shallow, "revenue_change": -.4}
        a, b = (fixed_cost_projection(self.facts, case) for case in (shallow, deep))
        self.assertLess(b["ebitda"], a["ebitda"])
        self.assertLess(a["ebitda"], 0)
        no_sales = fixed_cost_projection(self.facts, {**self.hist, "revenue_change": -1})
        self.assertEqual(no_sales["ebitda"], -42726)
        self.assertIsNone(no_sales["margin"])

    def test_cash_bridge_and_reverse(self):
        case = {**self.base, "ebitda_cash_realization": .5, "incremental_cash_adjustment": -100}
        r = fixed_cost_projection(self.facts, case)
        modeled = summarize(project(case, self.facts, self.schedule))
        self.assertAlmostEqual(modeled["Pre-interest operating cash"], 7944 + (r["ebitda"] - 5222) / 2 - 100)
        self.assertAlmostEqual(modeled["Cash available for debt service proxy"],
                               modeled["Pre-interest operating cash"] - case["capex"] - case["wc_use"])
        reverse, _ = study(self.base, self.facts, self.schedule, "revenue")
        self.assertEqual(reverse["funding"]["status"], "Crossing bracketed")
        self.assertLess(reverse["annual"]["high"], 10)

    def test_local_controls_and_reverse_export(self):
        from streamlit.testing.v1 import AppTest

        local = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=30).run()
        local.radio[0].set_value("Credit Intelligence").run()
        local.checkbox(key="credit_fixed_cost").set_value(True).run()
        self.assertFalse(local.exception)
        local.checkbox(key="credit_reverse_open").set_value(True).run()
        next(x for x in local.checkbox if x.label == "Use fixed-cost model in reverse stress testing").set_value(True).run()
        self.assertFalse(local.exception)
        self.assertTrue(any("fixed-cost model" in x.value for x in local.caption))

    def test_separate_timing_and_capex_assumptions(self):
        from credit_operating import incremental_working_capital, revised_capex

        effects = incremental_working_capital(36400, 18200, 364, (3, 2, -1))
        self.assertEqual(effects, {"Receivables": 300, "Inventory": 100, "Payables": 50})
        self.assertEqual(revised_capex(3855, 100, 200, 50), 3905)
        with self.assertRaises(ValueError):
            revised_capex(3855, 0, 200, 201)
