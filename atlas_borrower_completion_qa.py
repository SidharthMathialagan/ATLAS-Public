import unittest
from pathlib import Path
from unittest.mock import patch

from bank_risk_evidence import JPM_FACTS, PEERS, conditional_cet1
from borrower_scenarios import carrying_reconciliation, compare_operating_models, funding_bridge
from financial_engine import _filing_url, fetch_company
from home_depot_credit import HISTORICAL_CFADS, NONLEASE_PRINCIPAL, debt_totals


class CompletionChecks(unittest.TestCase):
    def test_xom_routes_point_in_time_and_preserves_predecessor_filing_link(self):
        def fake(url, email, *, fresh=False, provenance):
            provenance[url] = "Fresh SEC response"
            if "company_tickers" in url:
                return {"0": {"ticker": "XOM", "cik_str": 2115436}}
            if "submissions" in url:
                return {"sic": "2911"}
            return {"cik": 34088 if "0000034088" in url else 2115436}

        with patch("financial_engine.get_json", side_effect=fake):
            self.assertEqual(fetch_company("XOM", "test@example.invalid", cutoff="2026-06-30")["cik"], 34088)
            self.assertEqual(fetch_company("XOM", "test@example.invalid", cutoff="2026-12-02")["cik"], 2115436)
        self.assertIn("/data/34088/", _filing_url(2115436, {"accn": "0000034088-26-000093"}))
        self.assertIn("/data/2115436/", _filing_url(2115436, {"accn": "0002115436-26-000020"}))

    def test_kroger_calibration_and_borrower_funding(self):
        models, costs = compare_operating_models(sales=147642, ebit=1890, da=3332, cfo=7311, cash_interest=633,
                                                  growth=-.2, margin_pp=0, fixed_share=.3, realization=1,
                                                  additional_wc=0, cash_investment=3855)
        self.assertAlmostEqual(models[0]["EBITDA (USDm)"], 4177.6)
        self.assertAlmostEqual(models[1]["EBITDA (USDm)"], -4367.6)
        self.assertAlmostEqual(costs["fixed_cost"], 42726)
        self.assertIsNone(funding_bridge(5, 3, 0, 0, 0, 0, 0)["Coverage proxy (×)"])
        self.assertEqual(funding_bridge(1, 2, 10, 1, 6, 0, 1)["Unmet funding (USDm)"], 2)

    def test_home_depot_debt_perimeters_and_bank_capital(self):
        totals = debt_totals()
        self.assertEqual(totals["Reconciled long-term carrying total (USDm)"], 51308)
        self.assertEqual(totals["Current + noncurrent carrying (USDm)"], 51308)
        self.assertEqual(totals["Contractual nonlease principal across maturity buckets (USDm)"], 49397)
        self.assertEqual(HISTORICAL_CFADS, 15051)
        self.assertEqual(NONLEASE_PRINCIPAL, 4684)
        self.assertIsNone(carrying_reconciliation(10, [{"Carrying value (USDm)": None}]))
        self.assertEqual(carrying_reconciliation(10, [{"Carrying value (USDm)": 8}])["Unexplained difference (USDm)"], 2)
        self.assertAlmostEqual(conditional_cet1(0, 0, 0, 0)[2], 304146 / 2177516 * 100)
        self.assertEqual(len(PEERS), 5)
        facts = {label: value for _, label, value, _, _ in JPM_FACTS}
        self.assertEqual(sum(facts[key] for key in facts if "interest-bearing deposits," in key.lower()), facts["Deposits"])

    def test_new_offline_cases_and_exports(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file(str(Path(__file__).with_name("public_preview.py")), default_timeout=30).run()
        for case, title in (("HD · Debt structure", "Home Depot"), ("JPM · Bank Risk Intelligence", "Bank Risk Intelligence")):
            app.selectbox[0].set_value(case).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.text_input)
            self.assertTrue(any(title in h.value for h in app.subheader))
            self.assertTrue(app.get("download_button"))

    def test_reviewed_capex_requires_matching_period_and_accession(self):
        import pandas as pd
        from credit_search import reviewed_investment

        label = "Annual / Latest"
        baseline = {"cik": 354950, "table": pd.DataFrame({"Capital expenditure": [None]}, index=[label]),
                    "periods": {label: {"start": "2025-02-03", "end": "2026-02-01", "filed": "2026-03-18"}},
                    "sources": pd.DataFrame([{"Period": label, "Metric": "Revenue",
                                              "Accession": "0001628280-26-019436"}])}
        result = reviewed_investment(baseline, label)
        self.assertEqual(result["table"].at[label, "Capital expenditure"], 3_679_000_000)
        self.assertIsNone(baseline["table"].at[label, "Capital expenditure"])
        self.assertIsNone(reviewed_investment({**baseline, "cik": 42}, label)["table"].at[label, "Capital expenditure"])
