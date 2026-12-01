import unittest
from decimal import Decimal

from audit import build_schedule, leverage, read_table


class KrogerAuditTests(unittest.TestCase):
    def setUp(self):
        rows = build_schedule()
        self.schedule = {row[0]: row[1:] for row in rows}
        self.assertEqual(len(rows), len(self.schedule))

    def value(self, name):
        return Decimal(self.schedule[name][0])

    def test_reported_inputs_trace_to_sources(self):
        source_ids = {row["id"] for row in read_table("sources.csv")}
        for fact in read_table("facts.csv"):
            self.assertIn(fact["source"], source_ids)
            self.assertTrue(fact["locator"])

    def test_cash_reconciles_and_ttm_uses_net_ytd(self):
        self.assertEqual(self.value("cfo_residual"), 0)
        self.assertEqual(self.value("cash_after_ppe"), 3456)
        self.assertEqual(self.value("capex_investment_residual"), 0)
        self.assertEqual(self.value("aug_ttm_cash_after_ppe"), 2384)
        self.assertEqual(self.value("working_capital_reconciliation_gap"), 98)
        self.assertEqual(self.value("finance_lease_cash_interest"), 89)
        self.assertEqual(self.value("longterm_cash_interest_coverage_proxy").quantize(Decimal(".01")), Decimal("9.55"))

    def test_debt_and_payments_do_not_double_count_leases(self):
        self.assertEqual(self.value("atlas_gross_funded_debt"), 17566)
        self.assertEqual(self.value("funded_cash_payments_2026"), 2583)
        self.assertEqual(self.value("audited_vs_release_total_debt"), 12)
        for check in ("funded_debt_residual", "maturity_principal_residual",
                      "finance_lease_schedule_residual", "operating_lease_schedule_residual"):
            self.assertEqual(self.value(check), 0)

    def test_distinct_leverage_definitions_and_missing_fields(self):
        self.assertEqual(self.value("atlas_ebitda"), 5222)
        self.assertEqual(self.value("investor_adjusted_ebitda_rebuilt"), 8224)
        self.assertEqual(self.value("investor_leverage_rebuilt").quantize(Decimal(".01")), Decimal("1.76"))
        self.assertEqual(self.value("reported_covenant_headroom"), Decimal("1.96"))
        self.assertEqual(self.value("implied_net_debt_gap"), Decimal("1783.04"))
        for name in ("independent_contract_ratio", "eligible_unrestricted_cash", "atlas_net_leverage", "dscr"):
            self.assertEqual(self.schedule[name][0], "")
            self.assertEqual(self.schedule[name][2], "Missing")

    def test_revolver_snapshots_and_ratio_guards(self):
        self.assertEqual(self.value("indicated_undrawn_revolver"), 2747)
        self.assertEqual(self.value("aug_indicated_undrawn_revolver"), 2746)
        self.assertIsNone(leverage(Decimal(1), Decimal(0)))
        self.assertIsNone(leverage(Decimal(1), Decimal(-1)))
        self.assertIsNone(leverage(None, Decimal(1)))
        self.assertEqual(leverage(Decimal(-2), Decimal(1)), Decimal(-2))


if __name__ == "__main__":
    unittest.main()
