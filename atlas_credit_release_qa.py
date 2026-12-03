from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import requests

from atlas_config import sec_contact
from financial_engine import get_json


class CreditReleaseChecks(TestCase):
    def test_contact_precedence_and_invalid_format(self):
        with TemporaryDirectory() as folder, patch.dict("os.environ", {}, clear=True):
            path = Path(folder) / "settings.toml"
            self.assertEqual(sec_contact(path=path), "")
            path.write_text('sec_contact = "fixture@example.invalid"')
            self.assertEqual(sec_contact(path=path), "fixture@example.invalid")
            with patch.dict("os.environ", {"ATLAS_SEC_CONTACT": "env@example.invalid"}):
                self.assertEqual(sec_contact(path=path), "env@example.invalid")
                self.assertEqual(sec_contact("session@example.invalid", path=path), "session@example.invalid")
            path.write_text("sec_contact = 5")
            with self.assertRaises(ValueError):
                sec_contact(path=path)

    def test_sec_throttle_cache_retry_and_access_denial(self):
        url = "https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json"
        transient = Mock(status_code=503)
        success = Mock(status_code=200)
        success.json.return_value = {"fixture": True}
        denied = Mock(status_code=403)
        denied.raise_for_status.side_effect = requests.HTTPError(response=denied)
        with patch("financial_engine._SEC_CACHE", {}), patch("financial_engine.time.sleep"), patch(
            "financial_engine.requests.get", side_effect=[transient, success, denied]
        ) as request:
            self.assertTrue(get_json(url, "fixture@example.invalid")["fixture"])
            self.assertTrue(get_json(url, "fixture@example.invalid")["fixture"])
            self.assertEqual(request.call_count, 2)
            with self.assertRaises(requests.HTTPError):
                get_json(url + "?denied", "fixture@example.invalid")
            self.assertEqual(request.call_count, 3)

    def test_credit_2026_timing_and_zero_fee_explanation(self):
        import pandas as pd
        from credit_workspace import interpretation, project, read_table, scenarios, summarize
        facts, debt, cases = scenarios()
        base = project(cases[0], facts, debt)
        amounts = pd.DataFrame(read_table("seasonality.csv"))[["cfo_ytd", "capex_ytd"]].astype(float)
        standalone = amounts.diff()
        standalone.iloc[0] = amounts.iloc[0]
        weights = standalone / amounts.iloc[-1]
        other = project({**cases[0], "cfo_weights": weights.cfo_ytd.tolist(),
                         "capex_weights": weights.capex_ytd.tolist()}, facts, debt)
        self.assertAlmostEqual(base[2]["coverage_proxy"], .7154, places=3)
        self.assertAlmostEqual(other[2]["coverage_proxy"], .087, places=3)
        self.assertAlmostEqual(summarize(base)["Coverage proxy"], summarize(other)["Coverage proxy"])
        self.assertIn("$0m of assumed upfront fees", interpretation(summarize(base), base, cases[0]))
        self.assertEqual(summarize(other)["Funding shortfall"], 0)

    def test_refresh_bypasses_recent_company_facts_and_labels_path(self):
        from unittest.mock import MagicMock, patch

        url = "https://data.sec.gov/fixture-refresh"
        response = MagicMock(status_code=200)
        response.json.side_effect = [{"version": 1}, {"version": 2}]
        sources = {}
        with patch("financial_engine.requests.get", return_value=response) as request:
            self.assertEqual(get_json(url, "fixture@example.invalid", provenance=sources)["version"], 1)
            self.assertEqual(sources[url], "Fresh SEC response")
            self.assertEqual(get_json(url, "fixture@example.invalid", provenance=sources)["version"], 1)
            self.assertEqual(sources[url], "Recent cache")
            self.assertEqual(get_json(url, "fixture@example.invalid", fresh=True, provenance=sources)["version"], 2)
            self.assertEqual(sources[url], "Fresh SEC response")
            self.assertEqual(request.call_count, 2)

    def test_public_case_routes_render_without_live_http_or_contact_input(self):
        from streamlit.testing.v1 import AppTest

        entrypoint = Path(__file__).with_name("public_preview.py")
        with patch("requests.sessions.Session.request",
                   side_effect=AssertionError("Public Preview attempted outbound HTTP")) as request:
            app = AppTest.from_file(str(entrypoint), default_timeout=25).run()
            for workspace, selector in (
                ("Credit Intelligence", "Public credit case"),
                ("Treasury & Debt Intelligence", "Treasury case"),
            ):
                next(widget for widget in app.radio
                     if widget.label == "Public research workspace").set_value(workspace).run()
                cases = next(widget.options for widget in app.selectbox if widget.label == selector)
                self.assertTrue(cases)
                for case in cases:
                    with self.subTest(workspace=workspace, case=case):
                        next(widget for widget in app.selectbox
                             if widget.label == selector).set_value(case).run()
                        self.assertFalse(app.exception)
                        self.assertFalse(any("sec contact" in widget.label.casefold()
                                             for widget in app.text_input))
            request.assert_not_called()
