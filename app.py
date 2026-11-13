"""Local Flask interface for the existing NBA analysis program."""

from datetime import date
from functools import lru_cache
import math
import os
import secrets
from uuid import uuid4

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for
import pandas as pd

import nbabetting as nba


app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=64 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)
MAX_PICKS = 12
DEMO_PLAYER = {"name": "Demo Guard", "url": "demo", "years": "Illustrative sample data"}


@app.before_request
def protect_forms():
    session.setdefault("csrf", secrets.token_hex(24))
    if request.method == "POST":
        token = request.form.get("csrf", "")
        if not secrets.compare_digest(token, session["csrf"]):
            abort(400, description="This form expired. Refresh the page and try again.")


@app.context_processor
def shared_context():
    return {"markets": nba.MARKETS, "csrf": session["csrf"],
            "slip": session.get("slip", []), "max_picks": MAX_PICKS}


def latest_season():
    today = date.today()
    return today.year + (today.month >= 10)


def parse_seasons(value):
    value = value.strip().lower()
    try:
        if value.startswith("last "):
            count = int(value.split()[1])
            if len(value.split()) != 2 or not 1 <= count <= 20:
                raise ValueError
            end = latest_season()
            start = end - count + 1
        else:
            parts = value.split("-")
            if len(parts) not in (1, 2) or any(len(p.strip()) != 4 for p in parts):
                raise ValueError
            start, end = int(parts[0]), int(parts[-1])
        if not 1947 <= start <= end <= latest_season() or end - start >= 20:
            raise ValueError
        return [start, end]
    except (ValueError, IndexError):
        raise ValueError("Use a season ending year (2026), a range (2023-2026), or 'last 3'. Choose up to 20 seasons.") from None


def number(form, key, label, integer=False, optional=False):
    raw = form.get(key, "").strip()
    if optional and not raw:
        return None
    try:
        value = float(raw)
        if not math.isfinite(value) or value < 0 or (integer and not value.is_integer()):
            raise ValueError
        return int(value) if integer else value
    except ValueError:
        raise ValueError(f"{label} must be a nonnegative {'whole number' if integer else 'number'}.") from None


@lru_cache(maxsize=128)
def season_log(url, season):
    # Bounded in-memory cache; restarting the app refreshes downloaded seasons.
    return nba.get_season_gamelog(url, season)


def demo_logs():
    """Deterministic fictional games for trying the UI without network access."""
    return pd.DataFrame([
        {"Date": d, "PTS": 12 + (i * 7) % 29, "TRB": 2 + (i * 3) % 11,
         "AST": 1 + (i * 5) % 12, "3P": i % 6, "MP": 22 + i % 17,
         "FGA": 9 + i % 16, "3PA": 2 + i % 10, "START": i % 4 != 0}
        for i, d in enumerate(pd.date_range("2026-01-01", periods=36, freq="2D"))
    ])


def analyze(pick):
    warnings = []
    if pick["player_url"] == "demo":
        logs = demo_logs()
        warnings.append("Fictional 36-game sample. Season selection does not change demo data.")
    else:
        frames = []
        for season in range(pick["seasons"][0], pick["seasons"][1] + 1):
            try:
                frame = season_log(pick["player_url"], season).copy()
                if frame.empty:
                    raise ValueError("empty game log")
                frames.append(frame)
            except Exception:
                app.logger.warning("Could not load season %s for %s", season, pick["player_url"], exc_info=True)
                warnings.append(f"Season {season} could not be loaded and was excluded.")
        if not frames:
            return {"error": "No game logs could be loaded. The source may be unavailable, blocking requests, or have no data for these seasons.", "warnings": warnings}
        logs = pd.concat(frames, ignore_index=True)
    required = nba.MARKETS[pick["market"]]["needs"]
    if any(column not in logs for column in required):
        return {"error": "The downloaded table is missing statistics required for this market.", "warnings": warnings}
    result = nba.run_pick(pick, df_logs=logs)
    if result["sample_size"] == 0:
        return {"error": "No games match these filters. Try lowering or removing a filter.", "warnings": warnings}
    return {**result, "warnings": warnings}


def page(**kwargs):
    return render_template("index.html", matches=session.get("matches", []),
                           form=kwargs.pop("form", {}), default_season=latest_season(), **kwargs)


@app.get("/")
def index():
    return page()


@app.post("/search")
def search():
    name = request.form.get("name", "").strip()
    session.pop("matches", None)
    try:
        if not 3 <= len(name) <= 100:
            raise ValueError("Enter a player's first and last name.")
        matches = nba.find_player_urls_by_name(name)
        matches = [m for m in matches if m.get("name")]
        if not matches:
            flash("No players were returned. Check the name; Basketball Reference may also be unavailable or blocking requests. You can try the demo below.", "error")
        else:
            session["matches"] = matches
            flash(f"Found {len(matches)} candidate(s). Choose your player below.", "success")
    except ValueError as error:
        flash(str(error), "error")
    except Exception:
        app.logger.exception("Player search failed")
        flash("Player search is unavailable. Please try again later or use the demo.", "error")
    return redirect(url_for("index", _anchor="pick-builder"))


@app.post("/demo")
def demo():
    session["matches"] = [DEMO_PLAYER]
    flash("Demo selected. Build a pick using fictional sample games; no download needed.", "success")
    return redirect(url_for("index", _anchor="pick-builder"))


@app.post("/average")
def average_line():
    """Suggest a line from the player's selected seasons, before game filters."""
    try:
        pick_id = request.form.get("pick_id", "")
        if pick_id:
            pick = next((p for p in session.get("slip", []) if p["id"] == pick_id), None)
            if pick is None:
                raise ValueError("This pick no longer exists.")
            player_url = pick["player_url"]
        else:
            matches = session.get("matches", [])
            index = int(request.form.get("player", "-1"))
            if not 0 <= index < len(matches):
                raise ValueError("Select a player first.")
            player_url = matches[index]["url"]
        market = request.form.get("market", "")
        if market not in nba.MARKETS:
            raise ValueError("Choose a valid market.")
        result = analyze({"player_url": player_url, "market": market,
                          "seasons": parse_seasons(request.form.get("seasons", "")),
                          "filters": {}, "line": 0, "side": "OVER"})
        if "error" in result:
            return jsonify(error=result["error"], warnings=result["warnings"]), 422
        return jsonify(average=round(result["average"], 1),
                       suggested_line=math.floor(result["average"]) + 0.5,
                       sample_size=result["sample_size"], warnings=result["warnings"])
    except (ValueError, TypeError) as error:
        return jsonify(error=str(error)), 400
    except Exception:
        app.logger.exception("Average lookup failed")
        return jsonify(error="Could not load an average. You can enter a stat line manually."), 422


@app.get("/picks/<pick_id>/edit")
def edit_pick(pick_id):
    pick = next((p for p in session.get("slip", []) if p["id"] == pick_id), None)
    if pick is None:
        abort(404)
    form = {"pick_id": pick_id, "market": pick["market"], "side": pick["side"],
            "line": pick["line"], "seasons": f"{pick['seasons'][0]}-{pick['seasons'][1]}",
            "started": "" if pick["filters"].get("started") is None else ("yes" if pick["filters"]["started"] else "no")}
    form.update({k: v if v is not None else "" for k, v in pick["filters"].items() if k != "started"})
    return page(form=form, editing=pick)


@app.post("/picks")
def save_pick():
    slip = list(session.get("slip", []))
    pick_id = request.form.get("pick_id", "")
    editing = next((p for p in slip if p["id"] == pick_id), None)
    try:
        if pick_id and editing is None:
            raise ValueError("This pick no longer exists.")
        if editing:
            player = {"name": editing["player_name"], "url": editing["player_url"]}
        else:
            if len(slip) >= MAX_PICKS:
                raise ValueError(f"This local prototype supports up to {MAX_PICKS} picks per slip.")
            matches = session.get("matches", [])
            idx = int(request.form.get("player", "-1"))
            if not 0 <= idx < len(matches):
                raise ValueError("Search for and select a player first, or choose the demo.")
            player = matches[idx]
        market = request.form.get("market", "")
        side = request.form.get("side", "")
        if market not in nba.MARKETS or side not in ("OVER", "UNDER"):
            raise ValueError("Choose a valid market and side.")
        started = request.form.get("started", "")
        if started not in ("", "yes", "no"):
            raise ValueError("Choose a valid starting status.")
        filters = {"min_mp": number(request.form, "min_mp", "Minimum minutes", optional=True),
                   "started": {"": None, "yes": True, "no": False}[started]}
        for key, label in (("min_fga", "Minimum FGA"), ("min_3pa", "Minimum 3PA")):
            if key in nba.MARKETS[market]["filters"]:
                filters[key] = number(request.form, key, label, integer=True, optional=True)
        line = number(request.form, "line", "Line")
        pick = {"id": pick_id or uuid4().hex, "player_name": player["name"], "player_url": player["url"],
                "market": market, "side": side, "line": line,
                "seasons": parse_seasons(request.form.get("seasons", "")), "filters": filters}
        if editing:
            slip = [pick if p["id"] == pick_id else p for p in slip]
        else:
            slip.append(pick)
        session["slip"] = slip
        flash("Pick updated." if editing else "Pick added to your betslip.", "success")
        return redirect(url_for("index", _anchor="betslip"))
    except (ValueError, TypeError) as error:
        flash(str(error), "error")
        return page(form=request.form, editing=editing), 400


@app.post("/picks/<pick_id>/remove")
def remove_pick(pick_id):
    session["slip"] = [p for p in session.get("slip", []) if p["id"] != pick_id]
    flash("Pick removed.", "success")
    return redirect(url_for("index", _anchor="betslip"))


@app.post("/clear")
def clear():
    session["slip"] = []
    return redirect(url_for("index", _anchor="betslip"))


@app.post("/calculate")
def calculate():
    slip = session.get("slip", [])
    if not slip:
        flash("Add a pick before running the analysis.", "error")
        return redirect(url_for("index"))
    results = []
    for pick in slip:
        try:
            result = analyze(pick)
        except Exception:
            app.logger.exception("Pick analysis failed")
            result = {"error": "This pick could not be analyzed. Try different seasons or filters.", "warnings": []}
        results.append({"pick": pick, **result})
    probs = [r["prob"] for r in results if "prob" in r]
    mixed_data = len({p["player_url"] == "demo" for p in slip}) > 1
    parlay = math.prod(probs) if len(probs) == len(slip) and not mixed_data else None
    return page(results=results, parlay=parlay, mixed_data=mixed_data)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
