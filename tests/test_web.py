import unittest
from unittest.mock import patch

import pandas as pd

from app import app, demo_logs, season_log
import nbabetting as nba


class WebFlowTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True, SECRET_KEY="offline-test-key")
        self.client = app.test_client()
        self.client.get("/")
        with self.client.session_transaction() as session:
            self.csrf = session["csrf"]
        season_log.cache_clear()

    def post(self, path, **data):
        return self.client.post(path, data={"csrf": self.csrf, **data}, follow_redirects=True)

    def pick(self, **changes):
        return {"player": "0", "seasons": "2026", "market": "PTS", "side": "OVER",
                "line": "25.5", "started": "", **changes}

    def test_demo_add_edit_analyze_remove(self):
        self.assertIn(b"CourtSide", self.client.get("/").data)
        self.post("/demo")
        response = self.post("/picks", **self.pick())
        self.assertIn(b"Pick added", response.data)
        with self.client.session_transaction() as session:
            pick = session["slip"][0]
        self.assertIn(b"Edit your pick", self.client.get(f"/picks/{pick['id']}/edit").data)
        self.post("/picks", **self.pick(pick_id=pick["id"], market="PRA", line="35.5"))
        with patch("app.nba.run_pick", wraps=nba.run_pick) as engine:
            result = self.post("/calculate")
            self.assertEqual(engine.call_count, 1)
        self.assertIn(b"HISTORICAL HIT RATE", result.data)
        self.assertIn(b"FICTIONAL DEMO", result.data)
        self.assertIn(b"36", result.data)
        self.post(f"/picks/{pick['id']}/remove")
        with self.client.session_transaction() as session:
            self.assertEqual(session["slip"], [])

    def test_live_search_and_partial_season_failure(self):
        player = {"name": "Fixture Player", "url": "https://www.basketball-reference.com/players/f/fixtupl01.html", "years": "2024-25 to 2025-26"}
        with patch("app.nba.find_player_urls_by_name", return_value=[player]):
            self.post("/search", name="Fixture Player")
        self.post("/picks", **self.pick(seasons="2025-2026"))
        with patch("app.nba.get_season_gamelog", side_effect=[demo_logs(), ValueError("missing season")]):
            with self.assertLogs(app.logger, level="WARNING"):
                result = self.post("/calculate")
        self.assertEqual(result.status_code, 200)
        self.assertIn(b"Season 2026 could not be loaded", result.data)
        self.assertIn(b"HISTORICAL HIT RATE", result.data)

    def test_invalid_input_preserves_existing_slip(self):
        self.post("/demo")
        self.post("/picks", **self.pick())
        for changes in ({"line": "nan"}, {"line": "25"}, {"seasons": "2026-2021"},
                        {"market": "NOPE"}, {"side": "typo"}, {"min_mp": "-5"},
                        {"seasons": "last 0"}, {"player": "99"}):
            response = self.post("/picks", **self.pick(**changes))
            self.assertEqual(response.status_code, 400)
        with self.client.session_transaction() as session:
            self.assertEqual(len(session["slip"]), 1)

    def test_csrf_and_empty_calculation(self):
        self.assertEqual(self.client.post("/demo").status_code, 400)
        self.assertIn(b"Add a pick before", self.post("/calculate").data)

    def test_failure_isolated_from_other_picks(self):
        self.post("/demo")
        self.post("/picks", **self.pick())
        self.post("/picks", **self.pick(market="REB", line="7.5"))
        with patch("app.analyze", side_effect=[ValueError("source failure"), {"prob": .5, "sample_size": 10, "hits": 5, "average": 7, "warnings": []}]):
            with self.assertLogs(app.logger, level="ERROR"):
                response = self.post("/calculate")
        self.assertIn(b"could not be analyzed", response.data)
        self.assertIn(b"50.0", response.data)
        self.assertIn(b"Unavailable", response.data)

    def test_filters_and_engine_counts(self):
        pick = {"market": "PR", "line": 30.5, "side": "OVER", "filters": {"started": False}}
        logs = pd.DataFrame({"PTS": [30, 10], "TRB": [8, 4], "START": [True, False]})
        result = nba.run_pick(pick, df_logs=logs)
        self.assertEqual(result["sample_size"], 1)
        self.assertEqual(result["hits"], 0)
        self.assertEqual(result["average"], 14)
        self.assertIsNone(nba.run_pick(pick, df_logs=pd.DataFrame())["prob"])


if __name__ == "__main__":
    unittest.main()
