"""Save actual Basketball Reference logs and a ready-to-run five-player config."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

import pandas as pd

import nbabetting as nba


# Fixed before downloading/evaluating outcomes; example alternate point thresholds.
PLAYERS = [
    ("LeBron James", "j/jamesle01"),
    ("Stephen Curry", "c/curryst01"),
    ("Nikola Jokic", "j/jokicni01"),
    ("Jayson Tatum", "t/tatumja01"),
    ("Giannis Antetokounmpo", "a/antetgi01"),
]
POOL_PLAYERS = PLAYERS + [
    ("Kevin Durant", "d/duranke01"),
    ("Devin Booker", "b/bookede01"),
    ("Luka Doncic", "d/doncilu01"),
    ("Shai Gilgeous-Alexander", "g/gilgesh01"),
    ("Damian Lillard", "l/lillada01"),
    ("Joel Embiid", "e/embiijo01"),
    ("Donovan Mitchell", "m/mitchdo01"),
    ("Jalen Brunson", "b/brunsja01"),
    ("De'Aaron Fox", "f/foxde01"),
    ("Anthony Edwards", "e/edwaran01"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("real_player_data"))
    parser.add_argument("--pool", action="store_true", help="Download a 15-player pool")
    parser.add_argument("--start-season", type=int, default=2024)
    parser.add_argument("--end-season", type=int, default=2025)
    args = parser.parse_args()
    if args.start_season > args.end_season:
        parser.error("Start season must be at most end season.")
    args.output.mkdir(parents=True, exist_ok=True)
    picks, sources = [], []
    base_path = args.output if (args.output / "sources.json").exists() else Path("real_player_data")
    base_manifest_path = base_path / "sources.json"
    base_manifest = json.loads(base_manifest_path.read_text(encoding="utf-8")) if base_manifest_path.exists() else {}
    for name, player_id in POOL_PLAYERS if args.pool else PLAYERS:
        url = f"https://www.basketball-reference.com/players/{player_id}.html"
        filename = f"{player_id.split('/')[-1]}.csv"
        cached = base_path / filename
        reusable = (cached.exists() and
                    hashlib.sha256(cached.read_bytes()).hexdigest() == base_manifest.get("sha256", {}).get(filename))
        cached_frame = pd.read_csv(cached) if reusable else None
        frames = []
        for season in range(args.start_season, args.end_season + 1):
            cached_sources = [s for s in base_manifest.get("sources", [])
                              if s["player"] == name and s["season"] == season]
            if reusable and cached_sources and "Season" in cached_frame:
                frame = cached_frame[cached_frame["Season"] == season].copy()
                if not frame.empty:
                    frames.append(frame)
                    sources.extend(cached_sources)
                    print(f"Reusing verified logs: {name}, {season}", flush=True)
                    continue
            print(f"Downloading {name}, season ending {season}...", flush=True)
            frame = nba.get_season_gamelog(url, season)
            if frame.empty or not {"Date", "PTS"}.issubset(frame.columns):
                raise ValueError(f"Missing game data for {name}, {season}")
            frame["Season"] = season
            frames.append(frame)
            sources.append({"player": name, "season": season,
                            "url": url.replace(".html", f"/gamelog/{season}"),
                            "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
                            "rows": len(frame), "games_with_points": int(frame["PTS"].notna().sum())})
            time.sleep(2)
        destination = args.output / filename
        pd.concat(frames, ignore_index=True).to_csv(destination, index=False)
        picks.append({"player_name": name, "player_url": url, "csv": filename,
                      "market": "PTS", "side": "OVER", "line": 9.5, "filters": {}})
    config_path = args.output / "picks.json"
    config_path.write_text(json.dumps({"picks": picks}, indent=2), encoding="utf-8")
    manifest = {"description": "Actual regular-season player logs; fixed example 10+ point legs.",
                "sources": sources,
                "sha256": {p["csv"]: hashlib.sha256((args.output / p["csv"]).read_bytes()).hexdigest()
                           for p in picks}}
    (args.output / "sources.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved real logs and config: {config_path.resolve()}")


if __name__ == "__main__":
    main()
