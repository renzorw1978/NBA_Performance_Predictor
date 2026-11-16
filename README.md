# CourtSide — local Flask NBA prop lab

A browser interface for `nbabetting.py`. Your existing Python file remains the
analysis engine; `app.py` handles web forms, browser sessions, and page rendering.
The website calls its player lookup, game-log loader, and `run_pick()` functions.
You can still run `python nbabetting.py` for the terminal version.

## Run on Windows / PowerShell

From this project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open **http://127.0.0.1:5000** in your browser. Stop the server with Ctrl+C.
If `.venv` already exists, skip the first command. Activation is not required.
This is a local development website, bound to your computer's loopback address.

## Try the website

1. Search for a player's first and last name, or select **Try sample data**.
2. Select a candidate and enter a season ending year, range, or `last 3`.
   `2026` means 2025–26; `2027` means 2026–27. `last 3` includes the ongoing
   season using October as the season rollover month.
3. Choose a market and over/under. The stat line uses the .5 midpoint of the
   player's average's whole-number interval for the selected market and seasons,
   before filters: 25.2, 25.8, and exactly 25 all suggest 25.5. The actual average
   is shown separately, rounded to one decimal.
   Changing the player, market, or seasons updates the suggestion. You can enter
   any nonnegative line yourself or click **Use suggested line** to restore it.
   Saved picks keep their existing line when opened for editing. If data cannot
   be loaded, enter a line manually. Over includes the threshold (`20` means
   `20+`); under excludes it (`under 20` means 19 or fewer for integer stats).
4. Optionally expand the game filters, then add the pick.
5. Add more picks, edit/remove existing ones, and select **Analyze betslip**.

Demo mode uses a fictional player and 36 deterministic sample games. Its season
input does not alter those games. It is a way to try the UI without needing
Basketball Reference access, not real player analysis. Mixed demo and real picks
do not receive a combined estimate.

## Project files

- `nbabetting.py`: existing player lookup and statistical engine, also usable as a CLI.
- `app.py`: Flask routes, basic validation, bounded game-log cache, and web adapter.
- `templates/index.html`: search, pick builder, betslip, and results page.
- `static/style.css`: responsive styling.
- `static/app.js`: market-specific filter visibility and loading feedback.
- `tests/test_web.py`: offline integration tests with mocked source data.

Browser sessions hold up to 12 picks. They are signed cookies, not a database.
The default session signing key is generated on startup, so restarting invalidates
existing sessions. To retain them across restarts, set a private `FLASK_SECRET_KEY`
environment variable to a long random value. Game logs are cached in process memory
(128 season/player combinations); restart to refresh current-season data.

## Current limits and next work

- Real analysis depends on the existing Basketball Reference scraper. Its lookup
  guesses player IDs, and the source can block automated requests or change tables.
  A failed lookup is not proof that the player does not exist.
- Search and calculations run synchronously. Large season ranges can take time.
- Failed seasons are excluded with visible warnings. A result may use only part
  of the requested range.
- Lines are thresholds: over is `>=` and under is `<`, matching the original CLI.
  Whole-number lines use the intended X+ convention rather than push settlement.
- Results are historical hit rates, not calibrated future-game probabilities.
  Combined estimates multiply individual rates under an independence assumption;
  related or duplicate picks violate that assumption.
- There are no accounts, persistent database, hosting, defense filters, confidence
  intervals, or correlated-parlay model yet.
- Optional Google Fonts improve the typography. System fonts work without them.

Small engine changes needed by the web interface: parse downloaded player HTML
without requesting it twice; wrap literal HTML in `StringIO` for pandas compatibility;
normalize numeric/star starter values; compare starting status with equality; and
let `run_pick()` accept preloaded logs and return counts/averages for display.

## Test a five-leg bet at 70% combined confidence

Actual player logs are saved in `real_player_data/`, with source URLs, download
timestamps, row counts, and CSV hashes in `real_player_data/sources.json`.
The ready-to-run sample uses LeBron James, Stephen Curry, Nikola Jokic,
Jayson Tatum, and Giannis Antetokounmpo, each scoring 10+ points (over 9.5),
in the 2023-24 and 2024-25 regular seasons. These are fixed example thresholds,
not verified historical sportsbook offerings or prices.

Run the real-data test locally without another download:

```powershell
.\.venv\Scripts\python.exe backtest.py --config real_player_data/picks.json --output real_backtest_results
```

Real results go to `real_backtest_results/summary.json` and
`real_backtest_results/bets.csv`. Change the markets or lines in
`real_player_data/picks.json` for other tests, while keeping a fresh evaluation
period for any strategy chosen using these results. To download the original
two-season sample again (this resets its config to the five 10+ point legs):

```powershell
.\.venv\Scripts\python.exe fetch_real_data.py
```

Run the offline example:

```powershell
.\.venv\Scripts\python.exe backtest.py --demo
```

This writes `backtest_results/summary.json` and `backtest_results/bets.csv`.
The CSV includes each date's estimate, accept/reject decision, individual leg
estimates/sample sizes/outcomes, number of legs hit, and whether all five won.
The summary compares average predicted confidence with the actual win rate of
accepted bets. Demo games are fictional; this checks the algorithm, not NBA accuracy.

For real data, create a JSON config with exactly five different players:

```json
{
  "picks": [
    {"player_url": "player-1", "csv": "player1.csv", "market": "PTS", "side": "OVER", "line": 19.5},
    {"player_url": "player-2", "csv": "player2.csv", "market": "REB", "side": "OVER", "line": 3.5},
    {"player_url": "player-3", "csv": "player3.csv", "market": "AST", "side": "OVER", "line": 2.5},
    {"player_url": "player-4", "csv": "player4.csv", "market": "PTS", "side": "UNDER", "line": 35.5},
    {"player_url": "player-5", "csv": "player5.csv", "market": "PRA", "side": "OVER", "line": 19.5}
  ]
}
```

CSV paths are relative to the config. Each CSV needs `Date` and its market's
numeric stat columns (`PTS`, `TRB`, `AST`, or `3P`); one game per player per date.
Missing outcomes skip that date. Alternatively omit `csv`, provide the player's
actual Basketball Reference `player_url`, and add `"seasons": [2024, 2026]`
to download through the existing scraper. Download failures stop the test.

```powershell
.\.venv\Scripts\python.exe backtest.py --config my_picks.json --threshold 0.70 --min-games 30
```

The test fixes the five players, markets, and lines, then moves through shared
game dates. Each leg's rate uses only games strictly before that date, with at
least 30 valid earlier games by default. Their product must reach 70% to accept
the bet; a win requires all five actual outcomes to hit. 70% applies to the
whole slip. Five equally likely independent legs would each need about 93.1%.

Choose picks and lines before inspecting the evaluation period; selecting them
afterward biases the result. The first version uses all earlier games and no
postgame filters, avoiding leakage from actual minutes or shot attempts.
Shared dates mean all five players played that day, so results apply to that
subset; DNPs, voids, changing bookmaker lines, and payouts are not modeled.
Distinct players can still be correlated, so multiplied rates may be inaccurate.
Over uses `>=` and under uses `<`, matching the existing engine.
An observed rate near 70% is descriptive evidence only: small samples and
repeated bets using the same players limit the conclusion. No profit/ROI is
reported because bookmaker odds and stakes are not supplied.

## Random five-player historical test

`pool_backtest.py` randomly draws five different players per date from the saved
15-player pool, using seed 42 by default. It draws from players scheduled that
day with at least 30 earlier valid games, then accepts the slip only if the
product of their earlier hit rates is at least 70%. Each leg remains 10+ points.
Players can appear again on later dates; the same five players are not fixed
throughout the test. There is at most one candidate bet per date.

```powershell
.\.venv\Scripts\python.exe pool_backtest.py
```

Results are in `pool_backtest_results/bets.csv` and `summary.json`, including
the five player names for every evaluated bet. Change `--seed` to reproduce a
different draw; do not choose a seed based on which results win most often.
To fetch the pool again:

```powershell
.\.venv\Scripts\python.exe fetch_real_data.py --pool --output real_player_pool --start-season 2023 --end-season 2025
```

The expanded pool consists of 15 named high-scoring players from 2022-23 through 2024-25,
so it is not a random sample of the entire NBA. The random draw occurs before
current outcomes are inspected. A selected player's missing outcome skips that
date, with no replacement; skipped dates are counted in the summary. Thus the
win rate describes settled five-leg slips only and does not simulate bookmaker
void rules. This tests the **at least 70%** rule, not specifically bets close to
70%; inspect the average estimate alongside the observed rate. The lines are
example thresholds, not historical sportsbook odds, and this is not an ROI test.

## Run automated checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests use fictional fixtures and make no external requests. They verify the browser
flow and reuse of the existing engine; they do not certify live source access or
predictive accuracy.
