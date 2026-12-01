from synthetic_prices import synthetic_prices
import unittest

import pandas as pd

from peer_comparison import compare_peers, peer_explanation, peer_group, peer_markdown


class PeerChecks(unittest.TestCase):
    def test_curated_groups_exclude_subject_and_use_relevant_sector(self):
        for ticker, expected_sector in (("NVDA", "SOXX"), ("JPM", "XLF"), ("WMT", "XRT")):
            with self.subTest(ticker=ticker):
                _, sector, peers = peer_group(ticker)
                self.assertEqual(sector, expected_sector)
                self.assertNotIn(ticker, peers)
                self.assertTrue(3 <= len(peers) <= 5)
        self.assertIsNone(peer_group("UNKNOWN"))

    def test_returns_keep_exact_dates_and_missing_peer_is_isolated(self):
        dates = pd.to_datetime(["2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23"])
        prices = pd.DataFrame({"NVDA": [100, 98, 95, 90, 80], "QQQ": [100, 100, 100, 96, 80]}, index=dates)
        def fetch(symbol, start, end):
            self.assertEqual(str(start), "2026-11-17")
            self.assertEqual(str(end), "2026-11-21")
            close = pd.Series([100, 97, 95, 94, 60], index=dates, name=symbol)
            if symbol == "AMD":
                close = close.drop(dates[2])
            if symbol == "MRVL":
                raise RuntimeError("provider unavailable")
            return close, pd.Timestamp("2026-11-24T00:00Z")

        result = compare_peers("NVDA", "QQQ", "2026-11-18", 3, prices, fetch)
        table = result["table"].set_index("Ticker")
        self.assertEqual(str(result["end"]), "2026-11-20")
        self.assertAlmostEqual(table.at["NVDA", "Return (%)"], -10)
        self.assertAlmostEqual(table.at["AVGO", "Return (%)"], -6)
        self.assertAlmostEqual(table.at["AVGO", "Stock minus comparison (pp)"], -4)
        self.assertTrue(pd.isna(table.at["AMD", "Return (%)"]))
        self.assertTrue(pd.isna(table.at["MRVL", "Return (%)"]))
        self.assertIn("3 did better", peer_explanation(result))
        self.assertIn("Usable closing prices unavailable", peer_markdown(result))
        self.assertIn("Price retrieval unavailable", peer_markdown(result))


class DiscoveryChecks(unittest.TestCase):
    def test_discovery_uses_exact_industry_and_rejects_unsupported_listings(self):
        from peer_discovery import discover_peers

        def profile(description, industry="farm-heavy-construction-machinery", exchange="NYQ"):
            return {"longBusinessSummary": description, "industryKey": industry,
                    "industry": "Farm and construction machinery", "sectorKey": "industrials",
                    "currency": "USD", "quoteType": "EQUITY", "exchange": exchange}

        profiles = {
            "SUB": profile("Makes farm equipment, tractors and harvesters."),
            "AG": profile("Offers tractors and harvesting equipment."),
            "ADJ": profile("Offers construction equipment and mining supplies."),
            "OTHER": profile("Offers farm equipment", industry="specialty-industrial-machinery"),
            "NONUS": profile("Manufactures farm equipment and tractors", exchange="JPX"),
        }
        result = discover_peers("SUB", "2026-11-25", lambda _: tuple(profiles), profiles.__getitem__)
        self.assertEqual(list(result["peers"]), ["AG"])
        self.assertIn("farm equipment", result["peers"]["AG"])
        self.assertEqual(result["sector"][0], "XLI")

    def test_profile_outage_and_broad_description_do_not_invent_peers(self):
        from peer_discovery import discover_peers

        def outage(_):
            raise RuntimeError
        result = discover_peers("SUB", "2026-11-25", outage, outage)
        self.assertFalse(result["peers"])
        self.assertIsNone(result["sector"])
        self.assertIn("unavailable", result["note"])

    def test_reviewed_sandisk_and_existing_groups(self):
        from peer_discovery import discover_peers

        def unexpected(_):
            self.fail("Reviewed groups shouldn't depend on the classification feed.")

        for ticker, expected in (("SNDK", ("MU","SKHY")), ("JPM",("BAC","C","WFC","USB")),
                                 ("NVDA",("AMD","AVGO","MRVL","INTC","QCOM"))):
            result = discover_peers(ticker, "2026-11-25", unexpected, unexpected)
            self.assertEqual(tuple(result["peers"]), expected)
        result = discover_peers("SNDK", "2026-11-25", unexpected, unexpected)
        self.assertIn("Western Digital (WDC)", result["context"])

    def test_manual_symbols_and_outside_calendar(self):
        from peer_discovery import manual_symbols
        from peer_comparison import UnsupportedPeerListing

        manual, errors = manual_symbols("mu, MU, BRK-B, 285A.T, SPY", {"SPY"})
        self.assertEqual(manual, ["MU","BRK-B"])
        self.assertEqual(len(errors), 2)
        dates = pd.to_datetime(["2026-11-24","2026-11-25"])
        prices = pd.DataFrame({"SUB":[100,95],"SPY":[100,101]},index=dates)
        selection = {"group":"Manual","sector":None,"peers":{"MU":"Manual","ABCD":"Manual"},
                     "manual":("MU","ABCD"),"method":"User-adjusted selection"}
        def fetch(symbol, *_):
            if symbol == "ABCD":
                raise UnsupportedPeerListing(symbol)
            return pd.Series([50,100,98,200], index=pd.to_datetime(["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-27"]), name=symbol), pd.Timestamp("2026-11-26T00:00Z")
        result = compare_peers("SUB","SPY","2026-11-25",1,prices,fetch,
                               selection=selection,fetch_manual=fetch)
        self.assertIn("stock minus peer -3.00 pp", peer_explanation(result))
        self.assertIn("US-listed USD equity required",peer_markdown(result))

    def test_manual_override_updates_panel_narrative_and_export(self):
        from datetime import date
        from io import StringIO
        from pathlib import Path
        from unittest.mock import patch

        import streamlit as st
        from streamlit.testing.v1 import AppTest
        from event_engine import run_event_study

        path = Path(__file__).parent
        event = date(2025, 10, 14)
        prices = synthetic_prices(event, ("JPM", "SPY", "QQQ", "XLF", "BAC", "C", "WFC", "USB"))
        study = run_event_study(prices, "JPM", "SPY", event, window=1)
        app = AppTest.from_file(str(path / "app.py")).run()
        app.session_state["analysis"] = ("JPM", "SPY", event, prices.loc[:str(event), ["JPM", "SPY"]],
                                         study, "Synthetic adjusted-close fixture", None, None, None, event, None, None)

        class Quote:
            def __init__(self, symbol):
                self.symbol = symbol

            def get_info(self):
                return {"quoteType":"EQUITY", "currency":"USD", "exchange":"NYQ"}

            def history(self, start, end, **kwargs):
                key = "C" if self.symbol == "NEW" else self.symbol
                frame = prices[key].loc[lambda x:(x.index>=start)&(x.index<end)]
                return frame.to_frame("Close").assign(Volume=1000)

        with patch("yfinance.Ticker", Quote):
            app.radio[0].set_value("Market Intelligence").run()
            self.assertFalse(app.exception)
            self.assertEqual(tuple(app.session_state["atlas_peer_comparison"]["peers"]), ("BAC","C","WFC","USB"))
            app.multiselect[0].set_value(["BAC"])
            next(w for w in app.text_input if w.label == "Add US-listed tickers").set_value("NEW")
            next(w for w in app.button if w.label == "Apply comparisons").click().run()
            self.assertFalse(app.exception)
            result = app.session_state["atlas_peer_comparison"]
            self.assertEqual(set(result["peers"]), {"BAC","NEW"})
            self.assertIn("NEW returned", peer_explanation(result))
            with patch.object(st, "download_button", wraps=st.download_button) as downloads:
                app.radio[0].set_value("Research Reports").run()
            self.assertFalse(app.exception)
            files = {c.args[2]: c.args[1] for c in downloads.call_args_list}
            csv_file = next(v for k,v in files.items() if k.endswith("_peers.csv"))
            export = pd.read_csv(StringIO(csv_file))
            self.assertEqual(set(export.query("Role == 'Peer'").Ticker), {"BAC","NEW"})
            markdown = next(v for k,v in files.items() if k.endswith("integrated_report.md"))
            self.assertIn("NEW returned", markdown)
            self.assertNotIn("| C | Peer |", markdown)
            self.assertEqual(sum(k.endswith(".pdf") for k in files), 2)
