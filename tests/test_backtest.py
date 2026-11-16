import unittest

import pandas as pd

from backtest import backtest


class BacktestTests(unittest.TestCase):
    def setUp(self):
        self.picks = [{"player_url": str(i), "market": "PTS", "side": "OVER",
                       "line": 19.5, "filters": {}} for i in range(5)]
        self.logs = [pd.DataFrame({"Date": pd.date_range("2025-01-01", periods=12),
                                   "PTS": [25] * 12}) for _ in range(5)]

    def test_future_loss_cannot_change_earlier_prediction(self):
        self.logs[0].loc[10, "PTS"] = 10
        summary, rows = backtest(self.picks, self.logs, min_games=10)
        self.assertEqual(rows[0]["estimate"], 1)
        self.assertEqual(rows[0]["legs_hit"], 4)
        self.assertFalse(rows[0]["won"])
        self.assertAlmostEqual(rows[1]["estimate"], 10 / 11)
        self.assertEqual(summary["wins"], 1)
        self.assertEqual(summary["losses"], 1)
        self.assertEqual(summary["observed_win_rate"], .5)

    def test_threshold_applies_to_whole_bet(self):
        for frame in self.logs:
            frame.loc[0, "PTS"] = 10
        summary, rows = backtest(self.picks, self.logs, min_games=10)
        self.assertAlmostEqual(rows[0]["estimate"], .9 ** 5)
        self.assertEqual(summary["accepted_bets"], 0)
        self.assertIsNone(summary["observed_win_rate"])

    def test_saved_dates_accept_mixed_iso_timestamp_formats(self):
        self.logs[0]["Date"] = [day.strftime("%Y-%m-%d %H:%M:%S" if i % 2 else "%Y-%m-%d")
                                for i, day in enumerate(self.logs[0]["Date"])]
        summary, _ = backtest(self.picks, self.logs, min_games=10)
        self.assertEqual(summary["accepted_bets"], 2)

    def test_missing_outcome_and_nonshared_dates_are_skipped(self):
        self.logs[0].loc[10, "PTS"] = float("nan")
        self.logs[1] = self.logs[1].iloc[:-1]
        summary, rows = backtest(self.picks, self.logs, min_games=10)
        self.assertEqual(rows, [])
        self.assertEqual(summary["shared_dates"], 11)
        self.assertEqual(summary["skipped_dates"], 11)

    def test_under_and_whole_number_threshold_match_engine(self):
        self.picks[0].update(side="UNDER", line=25)
        self.logs[0]["PTS"] = 24
        self.logs[0].loc[10, "PTS"] = 25
        _, rows = backtest(self.picks, self.logs, min_games=10)
        self.assertFalse(rows[0]["leg_1_hit"])

    def test_invalid_or_leaking_inputs_are_rejected(self):
        self.picks[0]["filters"] = {"min_mp": 30}
        with self.assertRaisesRegex(ValueError, "postgame"):
            backtest(self.picks, self.logs)
        self.picks[0]["filters"] = {}
        self.picks[0]["player_url"] = "1"
        with self.assertRaisesRegex(ValueError, "different players"):
            backtest(self.picks, self.logs)
        self.picks[0]["player_url"] = "0"
        self.logs[0].loc[1, "Date"] = self.logs[0].loc[0, "Date"]
        with self.assertRaisesRegex(ValueError, "one valid game row"):
            backtest(self.picks, self.logs)


if __name__ == "__main__":
    unittest.main()
