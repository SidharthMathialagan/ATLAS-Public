import unittest

from liquidity_bridge import load_inputs, project


class LiquidityBridgeChecks(unittest.TestCase):
    def setUp(self):
        self.facts, self.schedule, self.scenarios = load_inputs()

    def test_cash_balances_and_original_obligations(self):
        for scenario in self.scenarios:
            rows = project(scenario, self.facts, self.schedule)
            self.assertEqual(len(rows), 4)
            self.assertAlmostEqual(sum(r["nonlease_principal"] for r in rows), 1366)
            self.assertAlmostEqual(sum(r["gross_finance_lease_payments"] for r in rows), 482)
            for index, row in enumerate(rows):
                if index:
                    self.assertAlmostEqual(row["opening_cash"], rows[index - 1]["closing_cash"])
                self.assertAlmostEqual(row["closing_cash"], row["opening_cash"] + row["cfads_proxy"]
                                       - row["scheduled_service_including_draw_interest"] - row["distributions"]
                                       + row["draw"] + row["assumed_refinancing_cash"])
                self.assertGreaterEqual(row["remaining_accessible_commitment"], 0)

    def test_no_refinancing_and_constrained_cash(self):
        base, _, severe, no_refi = self.scenarios
        base_q3 = project(base, self.facts, self.schedule)[2]
        no_refi_q3 = project(no_refi, self.facts, self.schedule)[2]
        self.assertAlmostEqual(base_q3["closing_cash"] - no_refi_q3["closing_cash"], 1250)
        severe_rows = project({**severe, "accessible_revolver": 300}, self.facts, self.schedule)
        self.assertGreater(max(row["funding_shortfall"] for row in severe_rows), 0)
        self.assertEqual(project({**base, "usable_cash": None}, self.facts, self.schedule), [])
