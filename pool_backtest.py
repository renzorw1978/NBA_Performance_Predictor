"""Choose at most one five-player slip per date from a saved real-player pool."""

import argparse
import json
from pathlib import Path
import random

import pandas as pd

from backtest import backtest, load_config, summarize
import nbabetting as nba


def run_pool(picks, logs, threshold=.70, min_games=30, seed=42):
    if len(picks) < 5 or len(picks) != len(logs):
        raise ValueError("Pool needs at least five picks with corresponding game logs.")
    if len({p["player_url"] for p in picks}) != len(picks):
        raise ValueError("Pool players must be unique.")
    # Validate all pool inputs through the existing fixed-slip validator.
    for i in range(len(picks)):
        indices = [i] + [j for j in range(len(picks)) if j != i][:4]
        backtest([picks[j] for j in indices], [logs[j] for j in indices],
                 threshold, min_games, evaluation_dates=[])
    frames = [f.assign(Date=pd.to_datetime(f["Date"], format="mixed").dt.normalize()) for f in logs]
    days = sorted(set.union(*(set(f["Date"]) for f in frames)))
    rows, eligible_dates, missing_dates, unavailable_dates = [], 0, 0, 0
    rng = random.Random(seed)
    for day in days:
        candidates = []
        for pick, frame in zip(picks, frames):
            # Date rows describe the historical schedule, including DNP rows.
            # Do not inspect current-day points or replace a selected DNP player.
            if not (frame["Date"] == day).any():
                continue
            result = nba.run_pick({**pick, "filters": {}}, frame[frame["Date"] < day])
            if result["sample_size"] >= min_games:
                candidates.append((result["prob"], pick["player_url"], pick, frame))
        if len(candidates) < 5:
            unavailable_dates += 1
            continue
        eligible_dates += 1
        chosen = rng.sample(sorted(candidates, key=lambda item: item[1]), 5)
        _, daily_rows = backtest([c[2] for c in chosen], [c[3] for c in chosen],
                                 threshold, min_games, evaluation_dates=[day])
        if not daily_rows:
            missing_dates += 1
            continue
        row = daily_rows[0]
        for i, candidate in enumerate(chosen, 1):
            row[f"leg_{i}_player"] = candidate[2].get("player_name", candidate[1])
        rows.append(row)
    summary = summarize(rows, threshold, eligible_dates)
    summary.update(pool_players=len(picks), calendar_dates=len(days),
                   insufficient_candidates_dates=unavailable_dates,
                   missing_selected_outcome_dates=missing_dates,
                   random_seed=seed,
                   selection_rule="One slip per date; uniformly sample five scheduled pool players with sufficient prior history before inspecting outcomes.")
    return summary, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("real_player_pool/picks.json"))
    parser.add_argument("--output", type=Path, default=Path("pool_backtest_results"))
    parser.add_argument("--threshold", type=float, default=.70)
    parser.add_argument("--min-games", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    picks, logs = load_config(args.config)
    summary, rows = run_pool(picks, logs, args.threshold, args.min_games, args.seed)
    summary.update(data_source=str(args.config), picks=picks)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    pd.DataFrame(rows).to_csv(args.output / "bets.csv", index=False)
    print(f"Evaluated: {summary['evaluated_bets']}; accepted: {summary['accepted_bets']}")
    print(f"Rejected by 70% rule: {summary['rejected_bets']}")
    print(f"Wins: {summary['wins']}; losses: {summary['losses']}")
    if summary["accepted_bets"]:
        print(f"Average estimate: {summary['mean_estimate']:.1%}; actual win rate: {summary['observed_win_rate']:.1%}")
    print(f"Skipped selected slips with missing outcomes: {summary['missing_selected_outcome_dates']}")
    print(f"Saved to {args.output.resolve()}")


if __name__ == "__main__":
    main()
