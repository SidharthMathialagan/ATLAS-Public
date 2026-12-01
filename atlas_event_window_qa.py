import json
from pathlib import Path
import unittest

import pandas as pd

from event_engine import run_event_study
from synthetic_prices import synthetic_prices


class ArchivedEventWindowChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        archived = Path(__file__).parent / "data" / "event_study_prices.csv"
        if not archived.exists():
            raise unittest.SkipTest("Private archived market fixture is unavailable")
        cls.prices = pd.read_csv(archived, index_col=0, parse_dates=True)

    def test_nvda_one_and_three_session_results(self):
        reference = Path(__file__).parent / "data" / "event_study_expectations.json"
        if not reference.is_file():
            self.skipTest("Private archived model results are unavailable")
        expected = json.loads(reference.read_text(encoding="utf8"))
        for benchmark, window, car, count, total in expected:
            with self.subTest(benchmark=benchmark, window=window):
                study = run_event_study(
                    self.prices, "NVDA", benchmark, "2026-11-18", window=window,
                )
                self.assertAlmostEqual(study["car_pp"], car, places=8)
                self.assertEqual(study["lower_count"], count)
                self.assertEqual(study["historical_windows"], total)
                self.assertEqual(len(study["daily_results"]), window)


class SessionEligibilityChecks(unittest.TestCase):
    def test_thanksgiving_holiday_and_early_close(self):
        from market_sessions import event_sessions, require_closed

        for date in ("2026-11-26", "2026-11-28"):
            with self.subTest(date=date), self.assertRaisesRegex(ValueError, "not a US"):
                event_sessions(date, 1)

        previous, sessions = event_sessions("2026-11-27", 3)
        self.assertEqual(str(previous.date()), "2026-11-25")
        self.assertEqual(sessions.strftime("%Y-%m-%d").tolist(),
                         ["2026-11-27", "2026-11-30", "2026-12-01"])
        with self.assertRaisesRegex(ValueError, "has not closed"):
            require_closed(sessions[:1], pd.Timestamp("2026-11-27T17:59Z"))
        self.assertEqual(require_closed(sessions[:1], pd.Timestamp("2026-11-27T18:00Z")),
                         pd.Timestamp("2026-11-27T18:00Z"))

    def test_reject_pre_close_cached_prices_and_missing_required_row(self):
        from market_sessions import check_event_prices, event_sessions

        previous, sessions = event_sessions("2026-11-27", 1)
        prices = pd.DataFrame({"stock": [100, 110], "market": [100, 105]},
                              index=sessions.insert(0, previous))
        now = pd.Timestamp("2026-11-27T18:45Z")
        with self.assertRaisesRegex(ValueError, "update is pending"):
            check_event_prices(prices, previous, sessions,
                               pd.Timestamp("2026-11-27T18:10Z"), now=now)
        with self.assertRaisesRegex(ValueError, "2026-11-25"):
            check_event_prices(prices.iloc[1:], previous, sessions, now, now=now)
        pd.testing.assert_frame_equal(
            check_event_prices(prices, previous, sessions, now, now=now), prices,
        )

    def test_three_session_study_cannot_skip_missing_interior_row(self):
        from market_sessions import check_event_prices, event_sessions

        previous, sessions = event_sessions("2026-11-18", 3)
        dates = pd.to_datetime(["2026-11-17", "2026-11-18", "2026-11-20", "2026-11-23"])
        prices = pd.DataFrame({"stock": [100, 105, 110, 115]}, index=dates)
        now = pd.Timestamp("2026-11-24T00:00Z")
        with self.assertRaisesRegex(ValueError, "2026-11-19"):
            check_event_prices(prices, previous, sessions, now, now=now)
        first = check_event_prices(prices, previous, sessions[:1], now, now=now)
        self.assertEqual(first.index.tolist(), [previous, sessions[0]])

    def test_year_boundary_and_summer_close(self):
        from market_sessions import event_sessions, require_closed

        _, sessions = event_sessions("2026-12-31", 3)
        self.assertEqual(sessions.strftime("%Y-%m-%d").tolist(),
                         ["2026-12-31", "2027-01-04", "2027-01-05"])
        _, sessions = event_sessions("2026-07-06", 1)
        self.assertEqual(require_closed(sessions, pd.Timestamp("2026-07-06T20:00Z")),
                         pd.Timestamp("2026-07-06T20:00Z"))


class SavedStudyDisplayChecks(unittest.TestCase):
    def test_dashboard_and_reports_accept_saved_study_without_window_metadata(self):
        from unittest.mock import patch
        import streamlit as st
        from streamlit.testing.v1 import AppTest

        path = Path(__file__).parent
        event = pd.Timestamp("2026-11-18")
        prices = synthetic_prices(event, ("NVDA", "QQQ", "SOXX", "SPY"))
        study = run_event_study(prices, "NVDA", "QQQ", event, window=1)
        study.pop("window")
        app = AppTest.from_file(str(path / "app.py")).run()
        app.session_state["analysis"] = (
            "NVDA", "QQQ", event.date(), prices.loc[:event, ["NVDA", "QQQ"]],
            study, "Saved local historical dataset (fallback)", None, None, None,
            event.date(), None, None,
        )

        class FixtureTicker:
            def __init__(self, symbol):
                self.symbol = symbol

            def history(self, **kwargs):
                return prices[self.symbol].loc[:event].rename("Close").to_frame()

        with patch("yfinance.Ticker", FixtureTicker):
            app.radio[0].set_value("Market Intelligence").run()
            self.assertFalse(app.exception)
            self.assertTrue(any(m.label == "1-session CAR" and m.value == f"{study['car_pp']:+.2f} pp"
                                for m in app.metric))
            self.assertTrue(any(m.value == "### Financial Interpretation" for m in app.markdown))
            self.assertTrue(any(e.label == "Understand the Metrics" for e in app.expander))
            with patch.object(st, "download_button", wraps=st.download_button) as download:
                app.radio[0].set_value("Research Reports").run()
            self.assertFalse(app.exception)
            self.assertEqual(sum(e.label == "Understand the Metrics" for e in app.expander), 4)
            report = next(call.args[1] for call in download.call_args_list
                          if call.args[2].endswith("1session_integrated_report.md"))
            self.assertIn("1-session window ending 2026-11-18", report)
            self.assertIn("did worse than the model estimated", report)
            self.assertIn("Every one of the 150 historical days", report)

    def test_market_explanation_distinguishes_raw_and_model_performance(self):
        from research_engine import market_explanation

        study = {"window": 1, "car_pp": -2.0, "lower_count": 0,
                 "historical_windows": 150}
        text = market_explanation("NVDA", "QQQ", {"NVDA": -1.0, "QQQ": -2.0}, study)
        self.assertIn("NVDA fell less than QQQ", text)
        self.assertIn("did worse than the model estimated", text)
        self.assertIn("Every one of the 150 historical days", text)
        study.update(car_pp=0.0, lower_count=75)
        text = market_explanation("NVDA", "QQQ", {"NVDA": 0.0, "QQQ": 0.0}, study)
        self.assertIn("nearly the same return", text)
        self.assertIn("close to the model's estimate", text)


class ConsecutiveHistoryChecks(unittest.TestCase):
    def setUp(self):
        from atlas_qa import sample_prices
        self.prices, self.event = sample_prices()

    def test_an_absent_close_disqualifies_both_adjacent_returns(self):
        baseline = run_event_study(self.prices, "NVDA", "QQQ", self.event)
        hole = baseline["estimation_dates"][45]
        following = baseline["estimation_dates"][46]
        for symbol in ("NVDA", "QQQ"):
            with self.subTest(symbol=symbol):
                prices = self.prices.copy()
                prices.loc[hole, symbol] = float("nan")
                result = run_event_study(prices, "NVDA", "QQQ", self.event)
                self.assertEqual(len(result["estimation_dates"]), 150)
                self.assertNotIn(hole, result["estimation_dates"])
                self.assertNotIn(following, result["estimation_dates"])
                self.assertEqual(len(result["gap_dates"]), 20)
                self.assertEqual(result["excluded_historical_returns"], 2)
                self.assertEqual(result["historical_windows"], 146)
                one = run_event_study(prices, "NVDA", "QQQ", self.event, window=1)
                self.assertEqual(one["historical_windows"], 150)
                self.assertAlmostEqual(one["car_pp"], one["daily_results"]["Abnormal"].iloc[0] * 100)

    def test_insufficient_history_and_omitted_event_close_fail_clearly(self):
        with self.assertRaisesRegex(ValueError, "valid consecutive-session returns"):
            run_event_study(self.prices.iloc[150:], "NVDA", "QQQ", self.event)
        index = self.prices.index.get_loc(self.event)
        with self.assertRaisesRegex(ValueError, "required event dates"):
            run_event_study(self.prices.drop(self.prices.index[index + 1]), "NVDA", "QQQ", self.event)
