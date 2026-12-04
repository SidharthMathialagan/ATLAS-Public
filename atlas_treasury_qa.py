import unittest

from home_depot_credit import annual_floating_interest_change, debt_totals, reference_rate_sensitivity


class TreasuryReferenceTests(unittest.TestCase):
    def test_filing_perimeters(self):
        totals = debt_totals()
        self.assertEqual(totals["Reconciled long-term carrying total (USDm)"], 51308)
        self.assertEqual(totals["Current + noncurrent carrying (USDm)"], 51308)
        self.assertEqual(totals["Contractual nonlease principal across maturity buckets (USDm)"], 49397)

    def test_reported_home_depot_backup_commitments(self):
        from home_depot_credit import BACKUP_FACILITIES

        self.assertEqual(sum(amount for _, amount, _ in BACKUP_FACILITIES), 11000)
        self.assertEqual(sum(amount for _, amount, date in BACKUP_FACILITIES if date == "July 2026"), 4500)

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
        self.assertEqual(sum(bool(row["Exact maturity date"]) for row in notes), 14)
        self.assertTrue(all(bool(row["Exact maturity date"]) == bool(row["Exact maturity source"]) for row in notes))
        september_2026 = {row["Coupon (%)"]: row["Exact maturity date"] for row in notes
                          if row["Maturity month"] == "2026-09"}
        self.assertEqual(september_2026, {2.125: "2026-09-15", 4.95: "2026-09-30"})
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

class FinancingCandidateTests(unittest.TestCase):
    def test_issuance_and_carrying_control_are_separate_evidence(self):
        from treasury_filing import financing_table_candidates

        html = """<table>
        <tr><th>Millions</th><th>Principal Amount Issued</th><th>Net Proceeds</th></tr>
        <tr><td>Verizon 3.250% notes due 2032</td><td>€</td><td>1,000</td><td>1,142</td></tr>
        <tr><td>Verizon 5.250% notes due 2035(3)</td><td>2,250</td><td>1,676</td></tr>
        </table><table>
        <tr><th>Millions</th><th>2025</th><th>2024</th></tr>
        <tr><td>Finance leases</td><td>105</td><td>109</td></tr>
        <tr><td>Total debt</td><td>31,814</td><td>31,192</td></tr>
        </table>"""
        eur, unspecified, carrying = financing_table_candidates(html, 2025)
        self.assertEqual(eur["Explicit principal currency"], "EUR")
        self.assertEqual(eur["Issued principal (millions)"], 1000)
        self.assertEqual(eur["Maturity year"], 2032)
        self.assertIsNone(unspecified["Explicit principal currency"])
        self.assertEqual(carrying["Reported carrying control (millions)"], 31814)
        self.assertNotIn("Issued principal (millions)", carrying)


class NoteMaturityBoundsTests(unittest.TestCase):
    def test_month_bounds_and_exact_day(self):
        from datetime import date
        from treasury_debt import note_maturity_bounds

        notes = [{"Maturity month": "2024-02", "Exact maturity date": None, "Principal (USDm)": 50},
                 {"Maturity month": "2024-03", "Exact maturity date": "2024-03-15", "Principal (USDm)": 150}]
        low, high = note_maturity_bounds(notes, date(2024, 1, 1))
        self.assertAlmostEqual(low, (31 + 3 * 74) / 4 / 365.25)
        self.assertAlmostEqual(high, (59 + 3 * 74) / 4 / 365.25)
        self.assertIsNone(note_maturity_bounds(notes, date(2024, 2, 15)))


class NoteLedgerExtractionTests(unittest.TestCase):
    def test_named_carrying_date_and_control_differences(self):
        from datetime import date
        from treasury_filing import senior_note_ledger_candidates

        html = """<table><tr><th>Carrying Amount (1)</th></tr>
        <tr><th>in millions</th><th>Interest Payable</th><th>Principal Amount</th>
        <th>February 1, 2026</th><th>February 2, 2025</th></tr>
        <tr><td>3.00% Senior notes due April 2026</td><td>Semi-annually</td>
        <td>1,300</td><td>1,299</td><td>1,297</td></tr>
        <tr><td>Total senior notes</td><td>1,300</td><td>1,300</td><td>1,297</td></tr>
        </table>"""
        row, = senior_note_ledger_candidates(html, date(2026, 2, 1))
        self.assertEqual(row["Notes"][0]["Carrying value (USDm)"], 1299)
        self.assertEqual(row["Unexplained differences"], (0, 1))
        self.assertFalse(senior_note_ledger_candidates(html, date(2026, 1, 31)))

    def test_horizontal_principal_excludes_broad_debt_payments(self):
        from treasury_filing import annual_maturity_candidates

        html = """<table><tr><th>USDm</th><th>Total</th><th>2026</th><th>2027</th><th>2028</th>
        <th>2029</th><th>2030</th><th>Thereafter</th></tr>
        <tr><td>Debt payments</td><td>28</td><td>2</td><td>3</td><td>4</td><td>5</td><td>6</td><td>8</td></tr>
        <tr><td>Debt principal</td><td>21</td><td>1</td><td>2</td><td>3</td><td>4</td><td>5</td><td>6</td></tr>
        </table>"""
        row, = annual_maturity_candidates(html, 2026)
        self.assertEqual(row["Candidate total"], 21)


class BorrowerReverseFundingTests(unittest.TestCase):
    def test_proceeds_threshold_and_baseline_breach(self):
        from treasury_cases import funding_scenarios, reverse_borrower_funding

        options = dict(coupon=6, fee=1, fraction=.5, term=5, amortize=False)
        rows = funding_scenarios("Union Pacific", opening=100, operating_cash=5000,
                                 operating_reduction=0, incremental_wc=0, investment=3000,
                                 existing_interest=1200, other=0, capacity=200, **options)
        full = reverse_borrower_funding("Union Pacific", rows[0], capacity=200,
                                        coverage_target=1, coupon_upper=20, **options)
        proceeds = full[3]
        self.assertEqual(proceeds["status"], "Crossing bracketed")
        expected = (1521 + 1200 - 100 - 2000 - 200) / .96
        self.assertLessEqual(1521-proceeds["high"], expected)
        self.assertGreaterEqual(1521-proceeds["low"], expected)
        none = reverse_borrower_funding("Union Pacific", rows[2], capacity=200,
                                        coverage_target=1, coupon_upper=20, **options)
        self.assertEqual(none[3]["status"], "Already breached")

    def test_private_route_renders_before_retrieval_and_runs_reverse(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_string(
            "from credit_workspace import table_md\n"
            "from treasury_cases_ui import render_treasury\n"
            "render_treasury(table_md)\n", default_timeout=20).run()
        next(x for x in app.selectbox if x.label == "Treasury case").set_value("Union Pacific").run()
        self.assertFalse(app.exception)
        inputs = dict(opening=100., operating_cash=5000., operating_reduction=0., incremental_wc=0.,
                      investment=3000., existing_interest=1200., other=0., capacity=200.)
        for key, value in inputs.items():
            app.number_input(key=f"treasury_Union Pacific_{key}").set_value(value)
        app.run()
        next(x for x in app.checkbox if x.label == "Run reverse tests on a displayed scenario").check().run()
        self.assertFalse(app.exception)
        result = next(x.value for x in app.dataframe if "Constraint" in x.value)
        self.assertEqual(len(result), 6)
        self.assertAlmostEqual(result.iloc[3]["Passing boundary or endpoint"], 438.5416667, delta=.01)
        labels = {item.proto.label for item in app.get("download_button")}
        self.assertIn("Download Treasury funding report (Markdown)", labels)
        self.assertIn("Download Treasury funding report (PDF)", labels)

class CaterpillarCovenantTests(unittest.TestCase):
    def test_parent_equity_reconciliation_and_subsidiary_scope(self):
        from treasury_covenants import cat_covenant_evidence, cat_net_worth, conditional_cfsc_coverage

        parent, coverage, monthly, year_end = cat_covenant_evidence()
        self.assertEqual(parent["Independently reconciled"], 21388)
        self.assertEqual(parent["Headroom on reported value"], 12388)
        self.assertEqual(cat_net_worth(21318 - 1000, -70 - 1000), 21388)
        for metric in (coverage, monthly, year_end):
            self.assertEqual(metric["Borrower"], "Cat Financial")
            self.assertIsNone(metric["Independently reconciled"])
        self.assertAlmostEqual(conditional_cfsc_coverage(-20, 10), 1.53 * .8 / 1.10)
        self.assertLess(conditional_cfsc_coverage(-20, 10), coverage["Threshold"])
        with self.assertRaises(ValueError):
            conditional_cfsc_coverage(0, -100)


class WalmartTreasuryCaseTests(unittest.TestCase):
    def test_walmart_schedule_and_funding_waterfall(self):
        from treasury_cases import CASES, annual_funding_waterfall, evidence_rows, funding_scenarios

        maturity_rows = evidence_rows("Walmart")
        self.assertEqual(maturity_rows[0]["Period"], "2027")
        self.assertEqual(maturity_rows[0]["Reporting date"], "2026-01-31")
        self.assertEqual(sum(row["Reported maturity (USDm)"] for row in maturity_rows), 38166)
        self.assertEqual(sum(value for _, value in CASES["Walmart"]["bridge"]), 38166)
        _, half, _ = funding_scenarios("Walmart", opening=100, operating_cash=33000,
                                       operating_reduction=1000, incremental_wc=200, investment=26642,
                                       existing_interest=1700, other=2500, capacity=100,
                                       coupon=6, fee=1, fraction=.5, term=5, amortize=False)
        final_cash = annual_funding_waterfall(half)[-1]["Running balance (USDm)"]
        expected = 100 + 33000 - 1000 - 200 - 26642 - 3542 - 1700 - 2500 + 1771 * .96 + 100
        self.assertAlmostEqual(final_cash, expected)
        self.assertAlmostEqual(final_cash, half["Closing cash (USDm)"] - half["Unmet funding (USDm)"])


class WalmartTreasuryFXTests(unittest.TestCase):
    def test_carrying_translation_uses_per_currency_shock_before_hedges(self):
        from treasury_cases import translate_walmart_debt_proxy

        rows = translate_walmart_debt_proxy({"EUR": 10, "GBP": -5, "JPY": 0})
        self.assertEqual(sum(row["Reported carrying value (USDm)"] for row in rows), 6020)
        self.assertAlmostEqual(sum(row["Gross change before hedging (USDm)"] for row in rows), 11.65)
        self.assertAlmostEqual(rows[1]["Conditional carrying-value proxy (USDm)"], 3493.15)

class NvidiaNoteEvidenceTests(unittest.TestCase):
    def test_note_scope_and_run_rate(self):
        from treasury_cases import CASES, nvidia_note_buckets, nvidia_note_summary
        self.assertEqual(sum(nvidia_note_buckets()), 8500)
        self.assertEqual(nvidia_note_buckets()[0], 1000)
        self.assertEqual(CASES["NVIDIA"]["carrying"], 8468)
        self.assertIsNone(CASES["NVIDIA"]["revolver"])
        self.assertAlmostEqual(nvidia_note_summary()["Annual face-coupon run rate (USDm)"], 242.625)
        self.assertAlmostEqual(nvidia_note_summary()["Weighted reported remaining term (years)"], 11.3352941)

    def test_remaining_term_table_uses_current_date_and_carrying_control(self):
        from datetime import date
        from treasury_filing import note_term_table_candidates

        html = """<table><tr><th>Expected Remaining Term (years)</th><th>Effective Interest Rate</th>
        <th>Jan 25, 2026</th><th>Jan 26, 2025</th></tr><tr><th>In millions</th></tr>
        <tr><td>3.20% Notes Due 2026</td><td>0.6</td><td>3.31%</td><td>1,000</td><td>999</td></tr>
        <tr><td>Unamortized debt discount and issuance costs</td><td>(32)</td><td>(31)</td></tr>
        <tr><td>Net carrying amount</td><td>968</td><td>968</td></tr></table>"""
        row, = note_term_table_candidates(html, date(2026, 1, 25))
        self.assertEqual(row["Notes"], [(2026, 3.2, .6, 1000)])
        self.assertEqual(row["Unexplained carrying difference (USDm)"], 0)
        self.assertFalse(note_term_table_candidates(html, date(2026, 1, 26)))

class ExxonPredecessorEvidenceTests(unittest.TestCase):
    def test_current_maturities_not_double_counted_and_rounding_visible(self):
        from treasury_cases import exxon_predecessor_debt
        row = exxon_predecessor_debt()
        self.assertEqual(row["Reported carrying debt (USDm)"], 43537)
        self.assertEqual(row["Current maturities included in notes and loans payable (rounded USDm)"], 6200)
        self.assertEqual(row["Precise noncurrent carry less rounded currency split (USDm)"], 41)


class TreasuryComparisonReportTests(unittest.TestCase):
    def test_pdf_keeps_first_maturity_table_for_all_five_borrowers(self):
        from unittest.mock import patch

        from reportlab.platypus import LongTable
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_string(
            "from credit_workspace import table_md\n"
            "from treasury_cases_ui import render_treasury\n"
            "render_treasury(table_md)"
        ).run()
        with patch("reportlab.platypus.LongTable", wraps=LongTable) as table:
            app.selectbox[0].select("Reviewed Treasury borrowers comparison").run()
        self.assertFalse(app.exception)
        maturity_rows = table.call_args_list[0].args[0]
        amounts = {(row[0].getPlainText(), row[-1].getPlainText()) for row in maturity_rows[1:]}
        self.assertIn(("Verizon", "11.08"), amounts)
        self.assertIn(("Union Pacific", "4.54"), amounts)
        self.assertEqual(len(amounts), 5)
        self.assertEqual(len(table.call_args_list), 4)
        exposure = next(item.value.set_index("Borrower") for item in app.dataframe
                        if "Post-hedge floating share (%)" in item.value)
        self.assertEqual(exposure.loc["Home Depot", "Post-hedge floating principal (USDm)"], 5400)
        self.assertEqual(exposure.loc["Verizon", "Post-hedge floating share (%)"], 21)
        self.assertEqual(exposure.loc["Walmart", "Post-hedge floating share (%)"], 27)
        self.assertTrue(exposure.loc[["Union Pacific", "NVIDIA"], "Post-hedge floating share (%)"].isna().all())
