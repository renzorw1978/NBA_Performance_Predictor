"""Walk-forward test of one fixed five-leg slip using earlier games only."""

import argparse
import json
import math
from pathlib import Path
import random

import pandas as pd

import nbabetting as nba


def backtest(picks, logs, threshold=0.70, min_games=30, evaluation_dates=None):
    """Evaluate on shared game dates; current-day outcomes never train the model.

    Picks/lines must be fixed before inspecting test outcomes. No automatic line
    selection or postgame filters are allowed. Missing outcomes skip the date.
    """
    if len(picks) != 5 or len(logs) != 5:
        raise ValueError("Supply exactly five picks and five game logs.")
    if not math.isfinite(threshold) or not 0 < threshold <= 1:
        raise ValueError("Threshold must be greater than 0 and at most 1.")
    if isinstance(min_games, bool) or not isinstance(min_games, int) or min_games < 1:
        raise ValueError("Minimum games must be a positive integer.")
    identities = [p["player_url"] for p in picks]
    if len(set(identities)) != 5:
        raise ValueError("Use five different players; repeated-player legs need a correlation model.")

    frames = []
    for pick, source in zip(picks, logs):
        if pick.get("filters") and any(v is not None for v in pick["filters"].values()):
            raise ValueError("This test does not use postgame minutes, starts, or shot filters.")
        if pick["market"] not in nba.MARKETS or pick["side"] not in ("OVER", "UNDER"):
            raise ValueError("Invalid market or side.")
        if not math.isfinite(pick["line"]) or pick["line"] < 0:
            raise ValueError("Lines must be finite and nonnegative.")
        frame = source.copy()
        frame["Date"] = pd.to_datetime(frame["Date"], format="mixed", errors="raise").dt.normalize()
        if frame["Date"].isna().any() or frame["Date"].duplicated().any():
            raise ValueError("Each player needs one valid game row per date.")
        for col in nba.MARKETS[pick["market"]]["needs"]:
            frame[col] = pd.to_numeric(frame[col], errors="raise")
            if not frame[col].dropna().map(math.isfinite).all():
                raise ValueError("Statistics must be finite numbers or missing.")
        frames.append(frame.sort_values("Date"))

    shared_dates = sorted(set.intersection(*(set(f["Date"]) for f in frames)))
    if evaluation_dates is not None:
        shared_dates = [day for day in shared_dates if day in set(evaluation_dates)]
    rows = []
    for day in shared_dates:
        probabilities, samples, outcomes = [], [], []
        for pick, frame in zip(picks, frames):
            clean_pick = {**pick, "filters": {}}
            prior = nba.run_pick(clean_pick, df_logs=frame[frame["Date"] < day])
            actual = nba.run_pick(clean_pick, df_logs=frame[frame["Date"] == day])
            if prior["sample_size"] < min_games or actual["prob"] is None:
                break
            probabilities.append(prior["prob"])
            samples.append(prior["sample_size"])
            outcomes.append(actual["hits"])
        if len(probabilities) != 5:
            continue
        estimate = math.prod(probabilities)
        row = {"date": day.date().isoformat(), "estimate": estimate,
               "accepted": estimate >= threshold, "legs_hit": sum(outcomes),
               "won": all(outcomes)}
        for i, (prob, sample, hit) in enumerate(zip(probabilities, samples, outcomes), 1):
            row.update({f"leg_{i}_estimate": prob, f"leg_{i}_sample": sample,
                        f"leg_{i}_hit": bool(hit)})
        rows.append(row)

    return summarize(rows, threshold, len(shared_dates)), rows


def summarize(rows, threshold, shared_dates):
    accepted = [r for r in rows if r["accepted"]]
    n = len(accepted)
    wins = sum(r["won"] for r in accepted)
    summary = {"threshold": threshold, "shared_dates": shared_dates,
               "skipped_dates": shared_dates - len(rows),
               "evaluated_bets": len(rows), "accepted_bets": n,
               "rejected_bets": len(rows) - n, "wins": wins, "losses": n - wins,
               "observed_win_rate": wins / n if n else None,
               "mean_estimate": sum(r["estimate"] for r in accepted) / n if n else None,
               "expected_wins": sum(r["estimate"] for r in accepted),
               "legs_hit_counts": {str(k): sum(r["legs_hit"] == k for r in accepted)
                                   for k in range(6)}}
    return summary


def demo_data():
    """Fictional independent players, each with a 94% hit chance, for a smoke test."""
    rng = random.Random(42)
    picks, logs = [], []
    for i in range(5):
        picks.append({"player_name": f"Fictional player {i + 1}", "player_url": f"demo-{i}",
                      "market": "PTS", "side": "OVER", "line": 19.5, "filters": {}})
        logs.append(pd.DataFrame({"Date": pd.date_range("2024-01-01", periods=400),
                                  "PTS": [25 if rng.random() < .94 else 10 for _ in range(400)]}))
    return picks, logs


def load_config(path):
    """Read saved CSVs or download each requested season through the existing scraper."""
    config = json.loads(path.read_text(encoding="utf-8"))
    picks = config["picks"]
    logs = []
    for pick in picks:
        if "csv" in pick:
            logs.append(pd.read_csv(path.parent / pick["csv"]))
        else:
            # Fail on a missing season rather than silently testing incomplete coverage.
            start, end = pick["seasons"]
            if start > end:
                raise ValueError("Season start must be at most season end.")
            logs.append(pd.concat([nba.get_season_gamelog(pick["player_url"], year)
                                   for year in range(start, end + 1)], ignore_index=True))
    return picks, logs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="Use clearly labeled fictional games")
    source.add_argument("--config", type=Path, help="JSON with five fixed picks and CSV paths or seasons")
    parser.add_argument("--threshold", type=float, default=.70)
    parser.add_argument("--min-games", type=int, default=30)
    parser.add_argument("--output", type=Path, default=Path("backtest_results"))
    args = parser.parse_args()
    try:
        picks, logs = demo_data() if args.demo else load_config(args.config)
        summary, rows = backtest(picks, logs, args.threshold, args.min_games)
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.error(str(error))
    summary["data_source"] = "FICTIONAL DEMO" if args.demo else str(args.config)
    summary["picks"] = picks
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    pd.DataFrame(rows, columns=list(rows[0]) if rows else
                 ["date", "estimate", "accepted", "legs_hit", "won"]).to_csv(args.output / "bets.csv", index=False)
    print(f"Data: {summary['data_source']}")
    print(f"Rule: accept all five legs together at >= {args.threshold:.1%}; {args.min_games}+ earlier games per leg.")
    print(f"Evaluated: {summary['evaluated_bets']}; accepted: {summary['accepted_bets']}; skipped dates: {summary['skipped_dates']}")
    if summary["accepted_bets"]:
        print(f"Wins: {summary['wins']}; losses: {summary['losses']}")
        print(f"Average estimate: {summary['mean_estimate']:.1%}; actual win rate: {summary['observed_win_rate']:.1%}")
        print("Legs hit (accepted bets): " + ", ".join(f"{k}/5: {v}" for k, v in summary["legs_hit_counts"].items()))
    else:
        print("No qualifying bets; no observed win rate available.")
    print("Estimates multiply historical rates and assume independence. Results do not establish future accuracy.")
    if args.demo:
        print("Fictional games verify the test runs; they do not validate real NBA data.")
    print(f"Saved report and individual bet results to {args.output.resolve()}")


if __name__ == "__main__":
    main()
