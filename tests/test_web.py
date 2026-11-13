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
        for changes in ({"line": "nan"}, {"line": "-1"}, {"seasons": "2026-2021"},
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

    def test_average_uses_selected_market_and_weighted_games(self):
        with self.client.session_transaction() as session:
            session["matches"] = [{"name": "Fixture Player", "url": "fixture", "years": "2025-2026"}]
        logs = [pd.DataFrame({"PTS": [10, 20], "TRB": [2, 4]}),
                pd.DataFrame({"PTS": [30], "TRB": [6]})]
        with patch("app.nba.get_season_gamelog", side_effect=logs):
            response = self.post("/average", **self.pick(seasons="2025-2026", market="PR", min_mp="40"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["average"], 24.0)
        self.assertEqual(response.json["sample_size"], 3)

    def test_average_failure_validation_and_saved_edit(self):
        self.post("/demo")
        self.assertEqual(self.post("/average", **self.pick(market="NOPE")).status_code, 400)
        self.post("/picks", **self.pick(line="20"))
        with self.client.session_transaction() as session:
            pick_id = session["slip"][0]["id"]
            self.assertEqual(session["slip"][0]["line"], 20)
            session["matches"] = []
        response = self.post("/average", **self.pick(pick_id=pick_id, market="REB"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["average"], round(demo_logs()["TRB"].mean(), 1))
        edited = self.client.get(f"/picks/{pick_id}/edit")
        self.assertIn(b'value="20.0"', edited.data)
        with patch("app.analyze", return_value={"error": "No data", "warnings": []}):
            self.assertEqual(self.post("/average", **self.pick(pick_id=pick_id)).status_code, 422)

    def test_average_line_can_be_saved_and_analyzed(self):
        self.post("/demo")
        value = self.post("/average", **self.pick()).json["suggested_line"]
        self.assertEqual(self.post("/picks", **self.pick(line=str(value))).status_code, 200)
        response = self.post("/calculate")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"HISTORICAL HIT RATE", response.data)

    def test_suggested_line_uses_half_point_from_unrounded_average(self):
        self.post("/demo")
        for average, expected in ((25.2, 25.5), (25.8, 25.5), (25.0, 25.5),
                                  (25.99, 25.5), (0.0, 0.5), (26.2, 26.5)):
            with self.subTest(average=average):
                with patch("app.analyze", return_value={"average": average, "sample_size": 10, "warnings": []}):
                    response = self.post("/average", **self.pick())
                self.assertEqual(response.json["suggested_line"], expected)
                self.assertEqual(response.json["average"], round(average, 1))


if __name__ == "__main__":
    unittest.main()
