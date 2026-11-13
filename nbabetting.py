#Renzo Rodriguez

import requests
import pandas as pd
import re
import unicodedata
import urllib.request
import urllib.error
import time
import math
from io import StringIO

#functions

SUFFIXES = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv", "v"}
HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Referer": "https://www.basketball-reference.com/",
        "Connection": "keep-alive",
    }
MARKETS = {
    "PTS": {"label": "Points", "needs": ["PTS"], "filters": ["min_mp", "started", "min_fga"]},
    "REB": {"label": "Rebounds", "needs": ["TRB"], "filters": ["min_mp", "started"]},
    "AST": {"label": "Assists", "needs": ["AST"], "filters": ["min_mp", "started"]},

    "3PM": {"label": "3-Pointers Made", "needs": ["3P"], "filters": ["min_mp", "started", "min_3pa"]},

    "PR":  {"label": "Points + Rebounds", "needs": ["PTS", "TRB"], "filters": ["min_mp", "started", "min_fga"]},
    "PA":  {"label": "Points + Assists",  "needs": ["PTS", "AST"], "filters": ["min_mp", "started", "min_fga"]},
    "RA":  {"label": "Rebounds + Assists","needs": ["TRB", "AST"], "filters": ["min_mp", "started"]},
    "PRA": {"label": "Points + Rebounds + Assists", "needs": ["PTS", "TRB", "AST"], "filters": ["min_mp", "started"]},
}

#normalizes a player name when given it
def normalize_name(full_name: str) -> tuple[str, str]:
    s = full_name.strip().lower()

    #removes accents/diacritics by .normalize("NKFD")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))

    #keep letters, spaces, hyphens, apostrophes, periods (suffix), then clean
    s = re.sub(r"[^a-z\s\-\.'']", " ", s)
    s = re.sub(r"\s+", " ", s).strip()

    parts = s.split(" ")
    #drop suffix if there
    if parts and parts[-1] in SUFFIXES:
        parts = parts[:-1]

    #handles multi-part last names by taking last token as last name
    #maybe improve
    if len(parts) < 2:
        raise ValueError("Need at least first and last name.")

    first = parts[0]
    last = parts[-1]

    #remove apostrophes/hyphens for ID generation
    first = re.sub(r"[-']", "", first)
    last = re.sub(r"[-']", "", last)

    return first, last

#generate player ID name(01..15)
def candidate_player_ids(full_name: str, max_try: int = 15) -> list[str]:
    first, last = normalize_name(full_name)
    base = f"{last[:5]:<5}".replace(" ", "") + f"{first[:2]:<2}".replace(" ", "")
    #return a list of base + 01..15 (02d means pad i into 0i)
    return [f"{base}{i:02d}" for i in range(1, max_try + 1)]

#creates a player url from id
def player_url_from_id(player_id: str) -> str:
    return f"https://www.basketball-reference.com/players/{player_id[0]}/{player_id}.html"

#downloads the html
def fetch_html_urllib(url:str) -> str:
    req = urllib.request.Request(url, headers=HEADERS, method="GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="ignore")

#players w the same url, decipher who is who, returns a dict w player like name, years, position
def get_player_page_identity(url: str, html: str) -> dict:
    if not isinstance(html, str):
        html = str(html)

    #ASSUMING <h1> is name
    m = re.search(r"<h1[^>]*>\s*(?:<span[^>]*>)?\s*([^<]+)\s*(?:</span>)?\s*</h1>", html, re.I)
    name = m.group(1).strip() if m else None

    #captures metadata, specifically years
    years = get_years_range(html)
    
    return {"url": url, "name": name, "years": years}

#creates a list of names and results to choose from
def find_player_urls_by_name(full_name: str, max_try: int = 15) -> list[dict]:
    ids = candidate_player_ids(full_name, max_try=max_try)
    results = []

    for pid in ids:
        url = player_url_from_id(pid)
        try:
            html = fetch_html_urllib(url)
            ident = get_player_page_identity(url, html)
            results.append(ident)
        except urllib.error.HTTPError as e:
#           print("HTTPError", e.code, url)
            break
        except Exception as e:
#           print("Other error", repr(e), url)
            break
        

    return results

#makes things readable to the html (removes comments)
def uncomment_tables(html: str) -> str:
    html = re.sub(r"<!--", "", html)
    html = re.sub(r"-->", "", html)
    return html

#gets the first and last years from a player page
def get_years_from_player_page(html: str) -> tuple[str | None, str | None]:
    html = uncomment_tables(html)

    try:
        tables = pd.read_html(StringIO(html))
    except Exception:
        return None, None
    
    #finds a column that has a season by season table
    season_col_table = None
    for t in tables:
        if "Season" in t.columns:
            season_col_table = t
            break

    if season_col_table is None:
        return None, None
    
    seasons = season_col_table["Season"].dropna().astype(str).tolist()

    #keeps first season string and last season string
    seasons = [s for s in seasons if re.match(r"^\d{4}-\d{2}$", s)]
    if not seasons:
        return None, None
    
    #order correctness
    seasons_sorted = sorted(seasons, key= lambda s: int(s[:4]))
    return seasons_sorted[0], seasons_sorted[-1]

def get_years_range(html: str) -> str | None:
    first, last = get_years_from_player_page(html)
    if first is None or last is None:
        return None

    return f"{first} to {last}"

#picks a player from a list of candidates
#used only in the terminal not flask
def choose_player(matches: list[dict]) -> dict:
    if not matches:
        raise ValueError("No matches found.")
    
    if len(matches) == 1:
        return matches[0]
    
    print("\nMultiple matches found:")
    for i, m in enumerate(matches, 1):
        print(f"{i}) {m.get('name')} | Years: {m.get('years')}")

    while True:
        choice = input("Select player number: ").strip()
        if choice.isdigit():
            idx = int(choice)
            if 1 <= idx <= len(matches):
                return matches[idx - 1]
        print("Invalid choice. Try again.")


#gets gamelog from a player url
def get_season_gamelog(player_url: str, season: int) -> pd.DataFrame:
    #convert regular html without gamelog to players/.../gamelog/xxx
    base = player_url.replace(".html", "")
    url = f"{base}/gamelog/{season}"

    tables = pd.read_html(url)
    #find table that looks like gamelog
    gamelog = None
    for t in tables:
        cols = [str(c) for c in t.columns]
        if "MP" in cols and "PTS" in cols and "Date" in cols:
            gamelog = t
            break
    if gamelog is None:
        raise ValueError("Game log table not found on the page.")
    
    #removes repetitave rows (ie, "Rk | Gcar | Gtm | Date | Team | Opp etc.")
    gamelog = gamelog[gamelog["Rk"] != "Rk"].copy()

    #convert date to datetime
    gamelog["Date"] = pd.to_datetime(gamelog["Date"], errors="coerce")

    #keeps rows w valid date
    gamelog = gamelog[gamelog["Date"].notna()].copy()

    #converting 35:12 into 35.2 (readable float)
    def convert_minutes(mp):
        if isinstance(mp, str) and ":" in mp:
            minutes, seconds = mp.split(":")
            return int(minutes) + int(seconds)/60
        return pd.NA
    
    gamelog["MP"] = gamelog["MP"].apply(convert_minutes)

    #started is *
    if "GS" in gamelog.columns:
        gamelog["START"] = gamelog["GS"].astype(str).str.strip().str.lower().isin(["*", "1", "1.0", "true"])
    else:
        gamelog["START"] = pd.NA

    #converting data into numbers
    for col in ["PTS", "TRB", "AST", "FG", "FGA", "3P", "3PA", "FT", "FTA"]:
        if col in gamelog.columns:
            gamelog[col] = pd.to_numeric(gamelog[col], errors="coerce")

    return gamelog

#gets multiple years gamelogs from a players url
#used only in the terminal not flask
def get_multi_year_gamelogs(player_url: str, start_season: int, end_season: int) -> pd.DataFrame:
    #combines a dataframe
    all_logs = []

    for season in range(start_season, end_season + 1):
        try:
            df = get_season_gamelog(player_url, season)
            df["Season"] = season
            all_logs.append(df)
            #print(f"Loadaed {season}: {len(df)} rows")
        except Exception as e:
            print(f"Skipped {season} (no data / error): {e}")
    
    if not all_logs:
        return pd.DataFrame()
    
    return pd.concat(all_logs, ignore_index=True)

#user friendly input to support 3 options
#used only in the terminal not flask
def parse_season_input(s: str) -> tuple[int, int]:
    s = s.strip().lower()

    if s.startswith("last"):
        n = int(s.split()[-1])
        end = 2026
        start = end - n + 1
        return start, end
    
    if "-" in s:
        a, b = s.split("-", 1)
        return int(a), int(b)
    
    yr = int(s)
    return yr, yr

def add_market_column(df, market:str) -> tuple[pd.DataFrame, str]:
    #returns the dataframe copy and what the user will need for it (ie PR needs points + rebounds)

    d = df.copy()

    if market == "PTS":
        return d, "PTS"
    if market == "REB":
        return d, "TRB"
    if market == "AST":
        return d, "AST"
    if market == "3PM":
        return d, "3P"
    
    if market == "PR":
        d["PR"] = d["PTS"] + d["TRB"]
        return d, "PR"
    if market == "PA":
        d["PA"] = d["PTS"] + d["AST"]
        return d, "PA"
    if market == "RA":
        d["RA"] = d["TRB"] + d["AST"]
        return d, "RA"
    if market == "PRA":
        d["PRA"] = d["PTS"] + d["TRB"] + d["AST"]
        return d, "PRA"
    
    raise ValueError("Unknown market.")

#prompt filter that lets the user choose filters based on what they want
#used only in the terminal not flask
def prompt_filters_for_market(market: str) -> dict:
    #returns a dict of filter settings
    #None means no filter in dict
    filt = {}

    #min minutes? need!
    mp_in = input("Min minutes played? (blank = no filter):  ").strip()
    filt["min_mp"] = float(mp_in) if mp_in else None

    #started? need!
    started_in = input("Started only? (y/n/blank = either): ").strip().lower()
    if started_in == "y":
        filt["started"] = True
    elif started_in == "n":
        filt["started"] = False
    else:
        filt["started"] = None

    #conditional filters
    if "min_fga" in MARKETS[market]["filters"]:
        fga_in = input("Min shots taken (FGA)? (blank = none): ").strip()
        filt["min_fga"] = int(fga_in) if fga_in else None

    if "min_3pa" in MARKETS[market]["filters"]:
        a3_in = input("Min 3PA? (blank = none): ").strip()
        filt["min_3pa"] = int(a3_in) if a3_in else None

    return filt

#apply filters, only if they exist
def apply_filters(df: pd.DataFrame, filters: dict) -> pd.DataFrame:
    d = df.copy()

    if filters.get("min_mp") is not None:
        d = d[d["MP"] >= filters["min_mp"]]

    if filters.get("started") is not None:
        d = d[d["START"] == filters["started"]]

    if filters.get("min_fga") is not None and "FGA" in d.columns:
        d = d[d["FGA"] >= filters["min_fga"]]

    if filters.get("min_3pa") is not None and "3PA" in d.columns:
        d = d[d["3PA"] >= filters["min_3pa"]]

    return d    

def run_pick(pick: dict, df_logs: pd.DataFrame | None = None) -> dict:
    # Flask can supply cached/downloaded logs; terminal usage still loads its own.
    if df_logs is None:
        df_logs = get_multi_year_gamelogs(pick["player_url"], pick["seasons"][0], pick["seasons"][1])
    if df_logs.empty:
        return {"sample_size": 0, "prob": None, "col": None}
    
    #df2 is a new dataframe with a market added to it, col is the market itself
    df2, col = add_market_column(df_logs, pick["market"])

    df_filt = apply_filters(df2, pick["filters"])

    #returns probabilty + sample size
    df_filt = df_filt.dropna(subset=[col]).copy()

    n = len(df_filt)
    if n == 0:
        return {"sample_size": 0, "prob": None, "col": col}
    
    if pick["side"] == "OVER":
        prob = float((df_filt[col] >= pick["line"]).mean())
    else:
        prob = float((df_filt[col] < pick["line"]).mean())
    
    return {"sample_size": n, "prob": float(prob), "col": col,
            "hits": int(round(prob * n)), "average": float(df_filt[col].mean())}

#pick loop (basically what you had before but repeats it)
#used only in the terminal not flask
def add_pick_flow() -> dict:
    player_name = input("Enter player name: ").strip()
    matches = find_player_urls_by_name(player_name)
    chosen = choose_player(matches)

    print("\nSelected:", chosen["name"])
    print("URL:", chosen["url"])
    print("Years:", chosen["years"])

    season_input = input("\nSeason (2026 or 2021-2025 or 'last x'): ")
    seasons = parse_season_input(season_input)

    side_in = input("Over or Under? (o/u): ").strip().lower()
    side = "OVER" if side_in in ("o", "over") else "UNDER"

    print("Markets:", ", ".join(MARKETS.keys()))
    market = input("Choose market (PTS/REB/AST/3PM/PR/PA/RA/PRA): ").strip().upper()
    if market not in MARKETS:
        raise ValueError("Invalid market.")

    line = float(input(f"Enter line for {market} (e.g., 25.5): ").strip())

    filters = prompt_filters_for_market(market)

    #returns a dict of the specific player probability
    return {
        "player_name": chosen["name"],
        "player_url": chosen["url"],
        "seasons": seasons,
        "market": market,
        "line": line,
        "filters": filters,
        "side": side,
    }

#runs the betslip totally (basically runs the main)
#used only in the terminal not flask
def run_betslip():
    slip = []

    while True:
        add = input("\nAdd a pick? (y/n): ").strip().lower()
        if add != "y":
            break
        try:
            slip.append(add_pick_flow())
        except Exception as e:
            print("Could not add pick:", e)


    if not slip:
        print("No picks.")
        return
    
    #prints results
    print("\n--- Result ---")
    probs = []
    for i, p in enumerate(slip, 1):
        result = run_pick(p)
        print(f"\n{i}) {p['player_name']} | {p['market']} {p['side']} {p['line']} | Seasons {p['seasons'][0]}-{p['seasons'][1]}")
        print("   Filters:", p["filters"])
        print("   Sample size:", result["sample_size"])
        print("   Probability:", result["prob"])
        probs.append(result["prob"])

    if all(x is not None for x in probs):
        print("\n(Assuming independence) Parlay probability:", math.prod(probs))

if __name__ == "__main__":
    run_betslip()




