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

## Verify

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests use fictional fixtures and make no external requests. They verify the browser
flow and reuse of the existing engine; they do not certify live source access or
predictive accuracy.
