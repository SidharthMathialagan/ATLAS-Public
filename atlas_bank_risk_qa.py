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
        next(x for x in app.number_input if x.label == "Analyst-verified accessible liquidity (USDm)").set_value(100000.)
        next(x for x in app.number_input if x.label == "Additional assets available for monetisation (USDm)").set_value(40000.)
        next(x for x in app.slider if x.label == "Assumed asset monetisation haircut (%)").set_value(25)
        import csv
        from unittest.mock import patch

        import streamlit as st

        next(x for x in app.number_input if x.label == "Additional provision (USDm)").set_value(1000.)
        with patch.object(st, "download_button", wraps=st.download_button) as downloads:
            app.run()
        self.assertFalse(app.exception)
        earnings_csv = next(
            call.args[1] for call in downloads.call_args_list
            if call.args[0] == "Download conditional quarterly earnings (CSV)"
        )
        earnings = next(
            row for row in csv.DictReader(earnings_csv.splitlines())
            if row["Measure"] == "Earnings proxy after provisions (USDm)"
        )
        self.assertEqual(float(earnings["Modeled quarterly value (USDm)"]), 17159)
        self.assertEqual(float(earnings["Additional provision (USDm)"]), 1000)
        self.assertEqual(earnings["Reporting date"], "2026-09-30")
        self.assertIn("sec.gov/Archives/", earnings["SEC earnings exhibit"])
        interpretation = next(element.value for element in app.markdown
                              if "The selected shocks reduce the quarterly earnings proxy" in element.value)
        self.assertIn("$3,710.00m, from $20,869.00m to $17,159.00m", interpretation)
        report = next(call.args[1] for call in downloads.call_args_list
                      if call.args[0] == "Bank risk report (Markdown)")
        self.assertIn(interpretation, report)
        bridge = next(table.value for table in app.dataframe if "Liquidity bridge" in table.value)
        values = dict(zip(bridge["Liquidity bridge"], bridge["USDm"], strict=True))
        self.assertAlmostEqual(values["Unmet funding (USDm)"], 9039.65)



class BankOperatingPeerTests(unittest.TestCase):
    def test_common_period_and_preprovision_reconciliation(self):
        from bank_risk_evidence import bank_peer_operating_rows

        rows = bank_peer_operating_rows()
        self.assertEqual(len(rows), 5)
        self.assertEqual({row["Quarter ended"] for row in rows}, {"2026-09-30"})
        self.assertEqual([row["Pre-provision earnings proxy (USDm)"] for row in rows],
                         [22877, 10236, 9893, 8127, 3455])
        self.assertEqual(rows[2]["Credit provision (USDm)"] + 83, 2586)


class DepositCostTests(unittest.TestCase):
    def test_repricing_and_migration_use_distinct_cohorts(self):
        from bank_risk_evidence import deposit_cost_sensitivity

        result = deposit_cost_sensitivity(2104778, 676015, 25, 50, 5, 3, .25)
        self.assertAlmostEqual(result["Incremental cost from repricing (USDm)"], 657.743125)
        self.assertAlmostEqual(result["Incremental cost from migration (USDm)"], 253.505625)
        self.assertAlmostEqual(result["Total incremental funding cost (USDm)"], 911.24875)


class BankPeerAssetQualityTests(unittest.TestCase):
    def test_funded_allowances_and_net_chargeoff_reconciliation(self):
        from bank_risk_evidence import bank_peer_loan_loss_rows

        rows = bank_peer_loan_loss_rows()
        self.assertEqual(len(rows), 5)
        self.assertEqual([row["Funded loan loss allowance (USDm)"] for row in rows],
                         [26272, 13005, 20091, 13819, 7815])
        self.assertEqual([row["Quarterly net loan charge-offs (USDm)"] for row in rows],
                         [2200, 1667 - 318, 2774 - 557, 983, 647 - 124])
        self.assertAlmostEqual(rows[1]["Funded loan allowance / loan basis (%)"], 1.03935233)

class PublicBankPeerPreviewTests(unittest.TestCase):
    def test_public_peer_evidence_and_private_inputs(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file("public_preview.py", default_timeout=25).run()
        next(x for x in app.selectbox if x.label == "Public credit case").set_value("JPM · Bank Risk Intelligence").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Expense / revenue proxy (%)" in table.value and len(table.value) == 5
                            for table in app.dataframe))
        self.assertTrue(any("Funded loan loss allowance (USDm)" in table.value and len(table.value) == 5
                            for table in app.dataframe))
        self.assertTrue(any("Reported annualized deposit rate (%)" in table.value and len(table.value) == 5
                            for table in app.dataframe))
        self.assertTrue(any("Calculated loans / deposits (%)" in table.value and len(table.value) == 5
                            for table in app.dataframe))
        self.assertTrue(any("Reported quarterly average LCR (%)" in table.value and len(table.value) == 5
                            for table in app.dataframe))
        self.assertTrue(any("Disclosure basis" in table.value and len(table.value) == 5
                            for table in app.dataframe))
        self.assertTrue(any("Reported standardized RWA (USDm)" in table.value and len(table.value) == 5
                            for table in app.dataframe))
        self.assertTrue(any("Reported ROTCE (%)" in table.value and len(table.value) == 5
                            for table in app.dataframe))
        self.assertTrue(any(x.label == "Download bank peer margins and returns (CSV)"
                            for x in app.get("download_button")))
        self.assertFalse(any(x.label == "Use deposit funding model in earnings sensitivity" for x in app.checkbox))


class BankDepositMixEvidenceTests(unittest.TestCase):
    def test_period_end_components_reconcile_for_all_five_banks(self):
        from bank_risk_evidence import bank_peer_deposit_rows
        rows = bank_peer_deposit_rows()
        self.assertEqual(len(rows), 5)
        self.assertEqual({r["Reporting date"] for r in rows}, {"2026-09-30"})
        self.assertTrue(all(r["Unexplained deposit difference (USDm)"] == 0 for r in rows))
        self.assertAlmostEqual(rows[2]["Noninterest-bearing share (%)"], 100 * 206487 / 1505322)


class BankPeerReturnsTests(unittest.TestCase):
    def test_returns_retain_each_basis_and_citi_attribution(self):
        from bank_risk_evidence import bank_peer_return_rows

        rows = bank_peer_return_rows()
        self.assertEqual(len(rows), 5)
        self.assertEqual({row["Quarter ended"] for row in rows}, {"2026-09-30"})
        self.assertEqual(rows[2]["Reported net income (USDm)"], 5420 - 175)
        self.assertIn("Managed", rows[0]["Margin basis"])
        self.assertIn("taxable-equivalent", rows[1]["Margin basis"])
        self.assertEqual(rows[4]["Reported ROTCE (%)"], 18.5)


class BankPeerCapitalTests(unittest.TestCase):
    def test_reported_standardized_capital_reconciles_at_issuer_precision(self):
        from bank_risk_evidence import bank_peer_capital_rows

        rows = bank_peer_capital_rows()
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[1]["RWA reporting increment (USDm)"], 1000)
        for row, decimals in zip(rows, (1, 1, 2, 2, 1), strict=True):
            with self.subTest(bank=row["Holding company"]):
                self.assertEqual(round(row["Calculated standardized CET1 (%)"], decimals),
                                 row["Reported standardized CET1 (%)"])
                self.assertLess(row["Reported CET1 capital (USDm)"], row["Reported Tier 1 capital (USDm)"])
                self.assertLess(row["Reported Tier 1 capital (USDm)"], row["Reported total capital (USDm)"])


class BankPeerProblemLoansTests(unittest.TestCase):
    def test_loans_reconcile_to_components_without_foreclosed_assets(self):
        from bank_risk_evidence import bank_peer_problem_loan_rows

        rows = bank_peer_problem_loan_rows()
        self.assertEqual([row["Loan balance (USDm)"] for row in rows],
                         [4550 + 4966, 5649 - 86 - 19, 1732 + 1522, 7359 - 299, 1324 - 21 - 19])
        self.assertEqual(len({row["SEC filing"] for row in rows}), 5)
        self.assertIn("nonperforming", rows[1]["Disclosure basis"])
        self.assertIn("nonaccrual", rows[2]["Disclosure basis"])


class BankPeerLiquidityTests(unittest.TestCase):
    def test_liquidity_uses_aligned_holding_company_period_and_disclosed_precision(self):
        from bank_risk_evidence import bank_peer_liquidity_rows

        rows = bank_peer_liquidity_rows()
        self.assertEqual({row["Quarter ended"] for row in rows}, {"2026-09-30"})
        lcr = [row["Reported quarterly average LCR (%)"] for row in rows]
        self.assertEqual(lcr, [round(100 * 995108 / 879872), 113, 114,
                               round(100 * 432461 / 353567), 109.1])
        self.assertTrue(all(row["Reported NSFR compliance"].startswith("Compliant") for row in rows))
        self.assertNotIn("Reported NSFR (%)", rows[0])


class BankRunoffTests(unittest.TestCase):
    def test_asset_haircuts_and_funding_gap(self):
        from bank_risk_evidence import conditional_deposit_runoff

        self.assertEqual(conditional_deposit_runoff(1000, 5, 20, 40, 0)["Liquidity after runoff (USDm)"], 10)
        self.assertEqual(conditional_deposit_runoff(1000, 5, 20, 40, 100)["Unmet funding (USDm)"], 30)
        self.assertEqual(conditional_deposit_runoff(1000, 0, 0, 40, 30)["Unmet funding (USDm)"], 0)
        with self.assertRaises(ValueError):
            conditional_deposit_runoff(1000, 5, 20, 40, 101)


class BankPeerFundingTests(unittest.TestCase):
    def test_funding_balances_and_same_date_ratios(self):
        from bank_risk_evidence import bank_peer_wholesale_funding_rows

        rows = bank_peer_wholesale_funding_rows()
        balances = [(1584641, 2780793), (1251260, 2038758), (819705, 1505322),
                    (1048113, 1502652), (415247, 531705)]
        self.assertEqual({row["Reporting date"] for row in rows}, {"2026-09-30"})
        self.assertEqual([row["Calculated loans / deposits (%)"] for row in rows],
                         [round(100 * loans / deposits, 2) for loans, deposits in balances])
        self.assertEqual(rows[3]["Reported securities or investments (USDm)"], 448356)
        self.assertIn("equity", rows[2]["Investment scope"])
        self.assertEqual([r["Reported short-term borrowings (USDm)"] for r in rows],
                         [71339, 62230, 61518, 38192, 21044])
        self.assertEqual([r["Separate securities financing line (USDm)"] for r in rows],
                         [703392, 315418, 410174, 220519, None])


class BankPeerDepositCostTests(unittest.TestCase):
    def test_rates_reconcile_to_reported_amounts_at_quarter_precision(self):
        from bank_risk_evidence import bank_peer_deposit_cost_rows

        rows = bank_peer_deposit_cost_rows()
        self.assertEqual({row["Quarter ended"] for row in rows}, {"2026-09-30"})
        self.assertEqual([row["Reported annualized deposit rate (%)"] for row in rows],
                         [2.18, 2.03, 2.76, 2.05, 2.22])
        for row in rows:
            approximate_rate = (row["Quarterly deposit interest expense (USDm)"]
                                / row["Average interest-bearing deposits (USDm)"] * 365 / 92 * 100)
            self.assertAlmostEqual(approximate_rate, row["Reported annualized deposit rate (%)"], delta=.01)


class BankPeerLoanMixTests(unittest.TestCase):
    def test_same_date_components_reconcile_to_filed_loan_balances(self):
        from bank_risk_evidence import bank_peer_loan_mix_rows

        rows = bank_peer_loan_mix_rows()
        self.assertEqual({r["Reporting date"] for r in rows}, {"2026-09-30"})
        self.assertEqual([r["Consumer or retail (USDm)"] for r in rows],
                         [645799, 490949, 418417, 400968, 202982])
        for row in rows:
            with self.subTest(bank=row["Holding company"]):
                total = row["Loans before credit allowance (USDm)"]
                retail = row["Consumer or retail (USDm)"]
                self.assertEqual(retail + row["Other portfolio (USDm)"], total)
                self.assertAlmostEqual(row["Consumer or retail share (%)"], 100 * retail / total)
                self.assertTrue(row["SEC filing"].startswith("https://www.sec.gov/"))


class BankPeerLongTermDebtCostTests(unittest.TestCase):
    def test_rates_reconcile_to_reported_average_debt_and_interest(self):
        from bank_risk_evidence import bank_peer_long_term_debt_cost_rows

        rows = bank_peer_long_term_debt_cost_rows()
        self.assertEqual({row["Quarter ended"] for row in rows}, {"2026-09-30"})
        self.assertEqual([row["Reported annualized rate (%)"] for row in rows],
                         [4.86, 4.95, 5.44, 5.40, 4.37])
        for row, factor in zip(rows, (365 / 92, 365 / 92, 365 / 92, 4, 365 / 92), strict=True):
            reconstructed = (row["Quarterly interest expense (USDm)"]
                             / row["Average long-term debt (USDm)"] * factor * 100)
            self.assertAlmostEqual(reconstructed, row["Reported annualized rate (%)"], delta=.025)


class BankPeerNSFRTests(unittest.TestCase):
    def test_matched_june_scopes_and_reported_rounding(self):
        from bank_risk_evidence import bank_peer_nsfr_rows

        rows = bank_peer_nsfr_rows()
        self.assertEqual({row["Quarter ended"] for row in rows}, {"2026-06-30"})
        self.assertEqual([row["Reported NSFR (%)"] for row in rows], [112.0, 117.1, 111.0, 122.0])
        for row in rows:
            check = (100 * row["Weighted available stable funding (USDm)"]
                     / row["Weighted required stable funding (USDm)"])
            self.assertAlmostEqual(check, row["Reported NSFR (%)"], delta=.5)


class FiledCapitalHeadroomTests(unittest.TestCase):
    def test_q3_headroom_uses_holding_company_standardized_requirements(self):
        from bank_risk_evidence import PEERS, USB_CET1_REQUIREMENT_SOURCE

        self.assertEqual([requirement for _, _, requirement, _ in PEERS],
                         [11.5, 10.0, 11.6, 8.50, 7.1])
        self.assertEqual([round(ratio - requirement, 2) for _, ratio, requirement, _ in PEERS],
                         [2.50, .90, 1.17, 1.53, 3.70])
        self.assertTrue(USB_CET1_REQUIREMENT_SOURCE.endswith("/exhibit991-ccar2026relea.htm"))


class BankPeerShortTermCostTests(unittest.TestCase):
    def test_source_lines_retain_scope_and_annualized_rate(self):
        from bank_risk_evidence import bank_peer_short_term_cost_rows

        rows = bank_peer_short_term_cost_rows()
        self.assertEqual([row["Reported annualized rate (%)"] for row in rows],
                         [4.00, 4.35, 5.14, 4.08, 4.58])
        self.assertIn("repos", rows[-1]["Funding scope"])
        self.assertIn("appear separately", rows[0]["Funding scope"])
        for row in rows:
            check = 100 * row["Quarterly interest expense (USDm)"] / row["Reported average balance (USDm)"] * 365 / 92
            self.assertAlmostEqual(check, row["Reported annualized rate (%)"], delta=.03)
