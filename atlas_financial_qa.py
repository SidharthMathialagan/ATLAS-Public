"""ATLAS v0.9 offline data-extraction regression tests.

Run: python atlas_financial_qa.py
No SEC network requests are made by this suite.
"""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch
import pandas as pd

from financial_engine import extract_financials
from valuation_engine import _extract_gaap_q4_eps, _fetch_fourth_quarter_eps, eps_snapshot, bridge

CIK = 2488

def fact(start, end, filed, value, form="10-Q", accn="0000002488-26-000100"):
    return {"start": start, "end": end, "filed": filed, "val": value,
            "form": form, "accn": accn}


def fixture():
    # AMD-like calendar, artificial values other than selected Q4 EPS.
    q3 = "0000002488-26-000190"
    q2 = "0000002488-26-000130"
    q1 = "0000002488-26-000055"
    k = "0000002488-26-000014"
    arr = {
        "RevenueFromContractWithCustomerExcludingAssessedTax": [
            fact("2025-12-28", "2026-09-26", "2026-11-04", 40e9, accn=q3),  # 9mo, NOT a quarterly anchor
            fact("2026-06-28", "2026-09-26", "2026-11-04", 13.377e9, accn=q3),
            fact("2026-03-29", "2026-06-27", "2026-08-05", 10e9, accn=q2),
            fact("2025-12-28", "2026-03-28", "2026-05-05", 10e9, accn=q1),
            fact("2024-12-29", "2025-12-27", "2026-02-04", 34.639e9, form="10-K", accn=k),
            fact("2025-06-29", "2025-09-27", "2025-11-04", 9.246e9, accn="0000002488-25-000190"),
        ],
        "GrossProfit": [fact("2026-06-28", "2026-09-26", "2026-11-04", 7.21e9, accn=q3)],
        "OperatingIncomeLoss": [fact("2026-06-28", "2026-09-26", "2026-11-04", 2.832e9, accn=q3)],
        "NetIncomeLoss": [fact("2026-06-28", "2026-09-26", "2026-11-04", 2.428e9, accn=q3)],
        "EarningsPerShareDiluted": [
            fact("2026-06-28", "2026-09-26", "2026-11-04", 0.75, accn=q3),
            fact("2026-03-29", "2026-06-27", "2026-08-05", 0.5, accn=q2),
            fact("2025-12-28", "2026-03-28", "2026-05-05", 0.3, accn=q1),
            fact("2025-06-29", "2025-09-27", "2025-11-04", 0.6, accn="0000002488-25-000190"),
        ],
        "NetCashProvidedByUsedInOperatingActivities": [
            fact("2025-12-28", "2026-09-26", "2026-11-04", 7.7e9, accn=q3),
            fact("2025-12-28", "2026-06-27", "2026-08-05", 4.8e9, accn=q2),
        ],
        "PaymentsToAcquirePropertyPlantAndEquipment": [
            fact("2025-12-28", "2026-09-26", "2026-11-04", .97e9, accn=q3),
            fact("2025-12-28", "2026-06-27", "2026-08-05", .64e9, accn=q2),
        ],
        "InterestExpense": [fact("2026-06-28", "2026-09-26", "2026-11-04", .062e9, accn=q3)],
    }
    usgaap = {tag: {"units": {"USD/shares" if tag == "EarningsPerShareDiluted" else "USD": rows}}
              for tag, rows in arr.items()}
    return {"cik": CIK, "entityName": "AMD-LIKE SYNTHETIC FIXTURE", "facts": {"us-gaap": usgaap}}


def fake_release(eps=.92):
    return {"Start": None, "End": date(2025,12,27), "Filed": date(2026,2,3),
            "EPS": eps, "Form": "8-K EX-99.1 (unaudited)",
            "Source": "SEC 8-K GAAP quarterly table", "URL": "https://www.sec.gov/Archives/edgar/data/2488/fixture/q4.html", "Priority": 0}


class FinancialTests(TestCase):
    def test_ytd_reconstruct_cash_flow(self):
        res = extract_financials(fixture(), date(2026, 11, 20))
        q = res["table"].loc["Quarterly / Latest"]
        self.assertAlmostEqual(q["Operating cash flow"], 2.9e9)
        self.assertAlmostEqual(q["Capital expenditure"], .33e9)
        self.assertAlmostEqual(q["Free cash flow"], 2.57e9)

    def test_provenance_has_two_components(self):
        res = extract_financials(fixture(), date(2026, 11, 20))
        component = res["sources"].loc[lambda d: d.Metric == "Operating cash flow"]
        self.assertEqual(set(component["Source role"]), {"Current YTD component", "Previous YTD component"})
        self.assertTrue(all("sec.gov/Archives" in x for x in component["Filing URL"]))

    def test_fiscal_start_must_match(self):
        data = fixture()
        flows = data["facts"]["us-gaap"]["NetCashProvidedByUsedInOperatingActivities"]["units"]["USD"]
        flows[1]["start"] = "2026-01-01"
        res = extract_financials(data, date(2026, 11, 20))
        self.assertTrue(pd.isna(res["table"].loc["Quarterly / Latest", "Operating cash flow"]))

    def test_prior_ytd_not_yet_filed(self):
        data = fixture()
        flows = data["facts"]["us-gaap"]["NetCashProvidedByUsedInOperatingActivities"]["units"]["USD"]
        flows[1]["filed"] = "2026-11-25"
        res = extract_financials(data, date(2026, 11, 20))
        self.assertTrue(pd.isna(res["table"].loc["Quarterly / Latest", "Operating cash flow"]))

    def test_cash_flow_does_not_mutate_eps(self):
        res = extract_financials(fixture(), date(2026, 11, 20))
        self.assertAlmostEqual(res["table"].loc["Quarterly / Latest", "Diluted EPS"], .75)

    def test_q4_exhibit_gaap_table(self):
        html = ("<h1>AMD Reports Fourth Quarter and Full Year 2025</h1>"
                "<h2>GAAP Quarterly Financial Results</h2>"
                "<table><tr><th></th><th>Q4 2025</th><th>Q4 2024</th></tr>"
                "<tr><td>Diluted earnings per share</td><td>$0.92</td><td>$0.29</td></tr></table>"
                "<h2>Non-GAAP Quarterly Financial Results</h2>"
                "<table><tr><td>Diluted earnings per share</td><td>$1.53</td></tr></table>")
        self.assertEqual(_extract_gaap_q4_eps(html, 2025), .92)

    def test_nested_table_cells(self):
        html = ("<h1>Fourth Quarter and Full Year 2025</h1>"
                "<h2>GAAP Quarterly Financial Results</h2>"
                "<table><tr><th>Metric</th><th>Q4 2025</th></tr>"
                "<tr><td><div>Diluted earnings <span>per</span> share</div></td>"
                "<td><div>$</div><span>0.92</span></td></tr></table>"
                "<h2>Non-GAAP Quarterly Financial Results</h2>")
        self.assertEqual(_extract_gaap_q4_eps(html, 2025), .92)

    def test_reject_wrong_fiscal_year(self):
        html = ("<h1>Fourth Quarter and Full Year 2024</h1>"
                "<h2>GAAP Quarterly Financial Results</h2>"
                "<table><tr><th>Q4 2024</th></tr>"
                "<tr><td>Diluted earnings per share</td><td>$0.29</td></tr></table>")
        self.assertIsNone(_extract_gaap_q4_eps(html, 2025))

    def test_reject_non_gaap_only(self):
        html = ("<h1>Fourth quarter 2025</h1><h2>Non-GAAP Quarterly Financial Results</h2>"
                "<table><tr><td>Q4 2025</td></tr><tr><td>Diluted earnings per share</td><td>$1.53</td></tr></table>")
        self.assertIsNone(_extract_gaap_q4_eps(html, 2025))

    def test_sec_8k_lookup_pipeline_mocked(self):
        from unittest.mock import patch
        subs = {"filings": {"recent": {"form": ["8-K"],
                 "filingDate": ["2026-02-03"],
                 "accessionNumber": ["0000002488-26-000014"],
                 "items": ["2.02,9.01"]}}}
        index = {"directory": {"item": [{"name": "q42025991.htm", "type": "EX-99.1"}]}}
        html = ("<h1>Fourth Quarter and Full Year 2025</h1>"
                "<h2>GAAP Quarterly Financial Results</h2>"
                "<table><tr><th></th><th>Q4 2025</th></tr>"
                "<tr><td>Diluted earnings per share</td><td>$0.92</td></tr></table>"
                "<h2>Non-GAAP Quarterly Financial Results</h2>")
        def get_json(url, email):
            return subs if "submissions/" in url else index
        _fetch_fourth_quarter_eps.cache_clear()
        with patch("valuation_engine._sec_json", side_effect=get_json), \
             patch("valuation_engine._sec_text", return_value=html):
            result = _fetch_fourth_quarter_eps(2488, date(2025,12,27),
                                                date(2026,11,19), "research@example.com")
        self.assertEqual(result["EPS"], .92)
        self.assertIn("q42025991.htm", result["URL"])

    def test_sec_8k_cutoff_blocks_late_disclosure_mocked(self):
        subs = {"filings": {"recent": {"form": ["8-K"],
                 "filingDate": ["2026-02-03"],
                 "accessionNumber": ["0000002488-26-000014"],
                 "items": ["2.02"]}}}
        _fetch_fourth_quarter_eps.cache_clear()
        with patch("valuation_engine._sec_json", return_value=subs), \
             patch("valuation_engine._sec_text") as txt:
            result = _fetch_fourth_quarter_eps(2488, date(2025,12,27),
                                                date(2026,2,1), "research@example.com")
        self.assertIsNone(result)
        txt.assert_not_called()

    @patch("valuation_engine._fetch_fourth_quarter_eps", return_value=fake_release())
    def test_q4_auto_recovered(self, lookup):
        with TemporaryDirectory() as td:
            s = eps_snapshot(fixture(), date(2026, 11, 19), Path(td) / "missing.csv", email="research@example.com")
        self.assertEqual(len(s["quarters"]), 4)
        self.assertEqual(s["quarters"].End.iloc[0], date(2025, 12, 27))
        self.assertAlmostEqual(s["eps"], .92+.3+.5+.75)
        self.assertEqual(s["quarters"].Source.iloc[0], "SEC 8-K GAAP quarterly table")

    @patch("valuation_engine._fetch_fourth_quarter_eps", return_value=None)
    def test_missing_q4_is_not_fabricated(self, lookup):
        with TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, "missing GAAP EPS"):
                eps_snapshot(fixture(), date(2026, 11, 19), Path(td) / "missing.csv", email="research@example.com")

    @patch("valuation_engine._fetch_fourth_quarter_eps", return_value=fake_release())
    def test_no_lookahead(self, lookup):
        # 2025 Q4 cannot be used before its 8-K release was filed.
        with TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                eps_snapshot(fixture(), date(2025, 12, 31), Path(td) / "missing.csv", email="research@example.com")

    def test_bridge_reconciles(self):
        val = bridge(100, 95, 5, 6)
        self.assertAlmostEqual(val["earnings_effect_pp"] + val["multiple_effect_pp"], val["price_change_pct"])


if __name__ == "__main__":
    main(verbosity=2)
