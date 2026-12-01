from datetime import date
from pathlib import Path
import unittest

from credit_search import credit_record, verified_snapshot
from credit_workspace import project, scenarios


class CreditSearchChecks(unittest.TestCase):
    def test_verified_filing_snapshots_and_missing(self):
        expected = {"NVDA": 96676, "WMT": 12660, "CAT": 7453, "XOM": 23612, "VZ": 20126}
        for ticker, amount in expected.items():
            with self.subTest(ticker=ticker):
                _, _, rows, level = verified_snapshot(ticker, date(2026, 11, 29), None)
                m = rows.set_index("Metric")
                row = "Operating cash flow less broader cash investment" if ticker in {"NVDA", "VZ"} else "Operating cash flow less cash PP&E"
                self.assertEqual(m.loc[row, "Value"], amount)
                self.assertEqual(m.loc["Eligible cash", "Evidence"], "Missing")
                self.assertEqual(level, 1)
        with self.assertRaises(ValueError):
            verified_snapshot("NVDA", date(2026, 2, 24), None)

    def test_live_shape_and_independent_dates(self):
        def item(value, *, balance=False):
            result = {"end": "2025-12-31", "val": value, "form": "10-K", "filed": "2026-02-10", "accn": "0000000123-26-000001"}
            return result if balance else {**result, "start": "2025-01-01"}
        facts = {tag: {"units": {"USD": [item(value, balance=balance)]}} for tag, value, balance in (
            ("Revenues", 100_000_000, False), ("OperatingIncomeLoss", 20_000_000, False),
            ("DepreciationDepletionAndAmortization", 5_000_000, False),
            ("LongTermDebtAndFinanceLeaseLiabilitiesCurrent", 10_000_000, True),
            ("LongTermDebtAndFinanceLeaseLiabilitiesNoncurrent", 30_000_000, True),
            ("ShortTermBorrowings", 5_000_000, True), ("CommercialPaper", 3_000_000, True),
            ("InterestExpense", 4_000_000, False),
            ("LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths", 10_000_000, True),
        )}
        payload = {"cik": 123, "sic": "3674", "ticker": "EXAMPLE", "facts":{"us-gaap": facts}}
        with self.assertRaises(ValueError):
            credit_record(payload, date(2026, 2, 9))
        _, _, rows, level = credit_record(payload, date(2026, 2, 10), date(2025, 12, 31))
        result = rows.set_index("Metric")["Value"]
        self.assertEqual(level, 2)
        self.assertEqual(result["Gross leverage proxy"], 1.8)
        self.assertEqual(result["Accrual interest coverage"], 5)
        with self.assertRaises(ValueError):
            credit_record({**payload, "sic": "6022"}, date(2026, 2, 10))

    def test_period_gap_and_repayment(self):
        facts, debt, presets = scenarios()
        base = project(presets[0], facts, debt)
        self.assertAlmostEqual(base[2]["coverage_proxy"], .7154, places=3)
        timing = {"cfo_weights": (0, .25, .25, .5), "accessible_revolver": 0,
                  "usable_cash": 0, "refinance": 0}
        shifted = project({**presets[0], **timing}, facts, debt)
        self.assertEqual(shifted[0]["cash_available_after_funding"], 0)
        self.assertGreater(shifted[1]["opening_unmet_funding"], 0)
        self.assertGreaterEqual(shifted[-1]["cumulative_new_unmet_funding"], shifted[0]["new_unmet_funding"])
        self.assertAlmostEqual(sum(x["pre_interest_cfo"] for x in shifted), sum(x["pre_interest_cfo"] for x in base))
        new = project({**presets[0], "replacement_principal_period": 3}, facts, debt)
        self.assertEqual(new[-1]["replacement_principal"], 1250)

    def test_search_from_clean_start(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=30).run()
        app.radio[0].set_value("Credit Intelligence").run()
        app.selectbox[0].set_value("Search SEC by ticker").run()
        app.text_input(key="credit_lookup_ticker").set_value("XOM")
        app.checkbox(key="credit_use_verified").set_value(True)
        next(button for button in app.button if button.label == "Retrieve credit financials").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Exxon Mobil" in h.value for h in app.subheader))

    def test_53_week_working_capital_and_complete_maturity_buckets(self):
        from credit_search import MATURITIES
        start, end, filed = "2025-01-26", "2026-01-31", "2026-03-01"
        earlier_start, earlier_end = "2024-01-28", "2025-01-25"

        def fact(amount, instant=False, prior=False):
            return {"val": amount * 1_000_000, "form": "10-K", "filed": "2025-03-01" if prior else filed,
                    "accn": "1-25-1" if prior else "1-26-1", "end": earlier_end if prior else end,
                    **({} if instant else {"start": earlier_start if prior else start})}

        facts = {"Revenues": [fact(371), fact(350, prior=True)],
                 "CostOfRevenue": [fact(200)],
                 "AccountsReceivableNetCurrent": [fact(31, True), fact(29, True, True)],
                 "InventoryNet": [fact(25, True), fact(15, True, True)],
                 "AccountsPayableCurrent": [fact(15, True), fact(5, True, True)],
                 **{tag: [fact(n, True)] for n, tag in enumerate(MATURITIES.values(), 1)}}
        data = {"cik": 1, "sic": "3711", "facts": {"us-gaap": {name: {"units": {"USD": rows}}
                                                               for name, rows in facts.items()}}}
        _, _, metrics, _ = credit_record(data, date(2026, 3, 1))
        values = metrics.set_index("Metric")["Value"]
        self.assertAlmostEqual(values["Days sales outstanding proxy"], 30)
        self.assertAlmostEqual(values["Cash conversion cycle proxy"], 48.55)
        self.assertEqual(values["Operating working capital"], 41)
        self.assertEqual(values["Debt principal across six maturity buckets"], 21)
        del data["facts"]["us-gaap"][list(MATURITIES.values())[-1]]
        _, _, metrics, _ = credit_record(data, date(2026, 3, 1))
        self.assertEqual(metrics.set_index("Metric").loc["Debt principal across six maturity buckets", "Evidence"], "Missing")
