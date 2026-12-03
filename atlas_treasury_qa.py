import unittest

from home_depot_credit import annual_floating_interest_change, debt_totals, reference_rate_sensitivity


class TreasuryReferenceTests(unittest.TestCase):
    def test_filing_perimeters(self):
        totals = debt_totals()
        self.assertEqual(totals["Reconciled long-term carrying total (USDm)"], 51308)
        self.assertEqual(totals["Current + noncurrent carrying (USDm)"], 51308)
        self.assertEqual(totals["Contractual nonlease principal across maturity buckets (USDm)"], 49397)

    def test_annual_interest_shocks(self):
        table = reference_rate_sensitivity()
        self.assertEqual(list(table.itertuples(index=False, name=None)),
                         [(50, 27), (100, 54), (200, 108), (300, 162)])
        self.assertEqual(annual_floating_interest_change(0), 0)


class InstrumentEvidenceTests(unittest.TestCase):
    def test_reviewed_notes_match_filing_control_totals(self):
        from treasury_debt import home_depot_notes

        notes = home_depot_notes()
        self.assertEqual(len(notes), 43)
        self.assertEqual(sum(row["Principal (USDm)"] for row in notes), 48800)
        self.assertEqual(sum(row["Carrying value (USDm)"] for row in notes), 47748)
        self.assertEqual(sum(bool(row["Exact maturity date"]) for row in notes), 3)
        self.assertEqual(sum(row["Principal (USDm)"] for row in notes
                             if row["Maturity month"].startswith("2026-")), 4550)

    def test_extractor_rejects_repaid_and_aggregate_rows(self):
        from treasury_debt import extract_note

        self.assertIsNone(extract_note("Total senior notes", 1000, 999))
        self.assertIsNone(extract_note("3.00% Senior notes due April 2026", 0, 0))
        floating = extract_note("Floating rate Senior notes due June 2028", 100, 99)
        self.assertEqual(floating["Contractual rate"], "Floating")
        self.assertIsNone(floating["Coupon (%)"])


class RefinancingTests(unittest.TestCase):
    def test_partial_replacement_and_one_time_fee(self):
        from borrower_scenarios import refinancing_terms

        result = refinancing_terms(maturing=1500, proceeds=750, old_rate_pct=5.15,
                                   new_rate_pct=6, fee_pct=1)
        self.assertAlmostEqual(result["Old annual interest run rate (USDm)"], 77.25)
        self.assertEqual(result["New annual interest run rate (USDm)"], 45)
        self.assertEqual(result["Net proceeds at issuance (USDm)"], 742.5)
        self.assertEqual(result["Maturity cash required after net proceeds (USDm)"], 757.5)


class IntegratedFundingTests(unittest.TestCase):
    def test_reference_scenarios_and_cash_conservation(self):
        from borrower_scenarios import integrated_refinancing

        for proceeds, interest, net, unmet in ((1500, 45, 1485, 0), (750, 22.5, 742.5, 500),
                                              (0, 0, 0, 1220)):
            with self.subTest(proceeds=proceeds):
                row, schedule = integrated_refinancing(
                    opening=100, cfads=5600, contractual_service=7129, other_uses=0,
                    capacity=209, minimum_cash=0, maturing=1500, proceeds=proceeds,
                    old_rate_pct=5.15, new_rate_pct=6, fee_pct=1, replacement_year_fraction=.5,
                    term_years=5, equal_principal=True)
                self.assertEqual(row["Replacement interest in transition (USDm)"], interest)
                self.assertEqual(row["Net proceeds at issuance (USDm)"], net)
                self.assertEqual(row["Unmet funding (USDm)"], unmet)
                self.assertEqual(sum(schedule), proceeds)
                self.assertAlmostEqual(row["Closing cash (USDm)"] - unmet,
                                       5700 - 7129 - interest + net + row["Draw (USDm)"])


class BorrowerTreasuryTests(unittest.TestCase):
    def test_filing_control_totals(self):
        from treasury_cases import CASES, comparison
        rows = comparison()
        self.assertEqual([r["Reported maturity total (USDm)"] for r in rows], [155817, 33492])
        for case in CASES.values():
            self.assertEqual(sum(value for _, value in case["bridge"]), case["carrying"])

    def test_union_pacific_combined_funding(self):
        from treasury_cases import funding_scenarios
        rows = funding_scenarios("Union Pacific", opening=100, operating_cash=6000, operating_reduction=1000,
                                 incremental_wc=300, investment=3800, existing_interest=1200,
                                 other=250, capacity=200, coupon=6, fee=1, fraction=.5,
                                 term=5, amortize=False)
        self.assertAlmostEqual(rows[1]["Unmet funding (USDm)"], 1040.92)
        self.assertEqual(rows[1]["Replacement principal due in year 5 after transition (USDm)"], 760.5)


class FilingDiscoveryTests(unittest.TestCase):
    def test_inline_xbrl_and_ambiguous_columns(self):
        from treasury_filing import annual_maturity_candidates
        years = ("2026", "2027", "2028", "2029", "2030", "Thereafter")
        rows = [f"<tr><td>{year}</td><td>$</td><td><ix:nonfraction>{i},000</ix:nonfraction></td></tr>"
                for i, year in enumerate(years, 1)]
        candidate = "<table>" + "".join(rows) + "</table>"
        ambiguous = candidate.replace("</ix:nonfraction></td>", "</ix:nonfraction></td><td>99</td>")
        found = annual_maturity_candidates(ambiguous + candidate, 2026)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["Filing table"], 2)
        self.assertEqual(found[0]["Candidate total"], 21000)


class TreasuryOperatingIntegrationTests(unittest.TestCase):
    def test_union_pacific_fixed_cost_cash_bridge(self):
        from treasury_cases import operating_funding_scenarios

        rows = operating_funding_scenarios(
            "Union Pacific", historical_interest=1200, revenue_change=-.1, margin_pp=0,
            fixed_share=.3, realization=1, incremental_wc=300, investment=3791,
            funding=dict(opening=100, existing_interest=1200, other=250, capacity=200,
                         coupon=6, fee=1, fraction=.5, term=5, amortize=False),
        )
        self.assertEqual(len(rows), 6)
        self.assertAlmostEqual(rows[0]["Cash available for debt service (USDm)"], 5167.9)
        self.assertAlmostEqual(rows[3]["Projected EBITDA (USDm)"], 10713.93)
        self.assertAlmostEqual(rows[3]["Cash available for debt service (USDm)"], 4801.93)


class TreasuryFXTests(unittest.TestCase):
    def test_gross_principal_translation_and_invalid_fx(self):
        from treasury_cases import translate_issued_principal
        self.assertEqual(translate_issued_principal(1000, 1.1, 10),
                         {"Reference principal (USDm)": 1100, "Shocked principal (USDm)": 1210,
                          "Gross change (USDm)": 110})
        self.assertEqual(translate_issued_principal(1000, 1.1, -10)["Gross change (USDm)"], -110)
        with self.assertRaises(ValueError):
            translate_issued_principal(1000, 1.1, -100)


class TreasuryCovenantTests(unittest.TestCase):
    def test_disclosed_capacity_and_conditional_clearance(self):
        from treasury_cases import covenant_debt_capacity
        self.assertEqual(covenant_debt_capacity(47700, 33500, 0, 0)["Capacity less defined debt (USDm)"], 14200)
        self.assertEqual(covenant_debt_capacity(47700, 33500, -20, 1000)["Capacity less defined debt (USDm)"], 3660)
        with self.assertRaises(ValueError):
            covenant_debt_capacity(47700, 33500, -100, 0)


class OfflineTreasuryPreviewTests(unittest.TestCase):
    def test_public_routes_never_call_live_filing_reader(self):
        from unittest.mock import patch
        from streamlit.testing.v1 import AppTest

        with patch("treasury_cases_ui.get_filing_html", side_effect=AssertionError("unexpected live access")) as fetch:
            app = AppTest.from_file("public_preview.py", default_timeout=20).run()
            self.assertIn("KR · Kroger", app.selectbox[0].options)
            app.radio[0].set_value("Treasury & Debt Intelligence").run()
            self.assertTrue(any(metric.label == "Senior note principal reviewed" for metric in app.metric))
            for choice in ("Verizon", "Union Pacific", "Verizon and Union Pacific comparison"):
                next(x for x in app.selectbox if x.label == "Treasury case").set_value(choice).run()
                self.assertFalse(app.exception)
                self.assertFalse(any(button.label == "Find annual maturity tables" for button in app.button))
            fetch.assert_not_called()
