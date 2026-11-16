import unittest

import pandas as pd

from pool_backtest import run_pool


class PoolTests(unittest.TestCase):
    def setUp(self):
        self.picks = [{"player_url": str(i), "market": "PTS", "side": "OVER",
                       "line": 9.5, "filters": {}} for i in range(10)]
        self.logs = [pd.DataFrame({"Date": pd.date_range("2025-01-01", periods=20),
                                  "PTS": [20] * 20}) for _ in self.picks]

    def test_random_players_vary_but_seed_reproduces_results(self):
        summary, rows = run_pool(self.picks, self.logs, min_games=10)
        _, repeated = run_pool(self.picks, self.logs, min_games=10)
        self.assertEqual(rows, repeated)
        groups = {tuple(row[f"leg_{i}_player"] for i in range(1, 6)) for row in rows}
        self.assertGreater(len(groups), 1)
        self.assertEqual(summary["accepted_bets"], 10)
        self.assertEqual(len({r["date"] for r in rows}), len(rows))

    def test_selected_missing_outcome_does_not_trigger_replacement(self):
        _, original = run_pool(self.picks, self.logs, min_games=10)
        player = original[0]["leg_1_player"]
        self.logs[int(player)].loc[10, "PTS"] = float("nan")
        summary, rows = run_pool(self.picks, self.logs, min_games=10)
        self.assertNotIn(original[0]["date"], [r["date"] for r in rows])
        self.assertEqual(summary["missing_selected_outcome_dates"], 1)

    def test_random_draw_is_not_selected_by_current_outcomes(self):
        _, original = run_pool(self.picks, self.logs, min_games=10)
        for log in self.logs:
            log.loc[10, "PTS"] = 0
        _, changed = run_pool(self.picks, self.logs, min_games=10)
        for i in range(1, 6):
            self.assertEqual(original[0][f"leg_{i}_player"], changed[0][f"leg_{i}_player"])
        self.assertEqual(original[0]["estimate"], changed[0]["estimate"])
        self.assertFalse(changed[0]["won"])


if __name__ == "__main__":
    unittest.main()
