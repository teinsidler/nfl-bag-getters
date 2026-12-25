"""This season's game-by-game lines for every player, from sportsdataverse (ESPN box scores).

Basketball-Reference asks bots to stay off its game-log pages, so game logs come from the
sportsdataverse releases on GitHub instead (CC BY 4.0, refreshed daily). Players are matched
to Basketball-Reference ids through their NBA Stats id: sportsdataverse's crosswalk maps ESPN
ids to NBA Stats ids, and each Basketball-Reference player page links its NBA Stats id. Players
the crosswalk misses fall back to name and team.

Run after parse_bbref.py (it reads data/nba/players.csv). Downloads are re-fetched each run
(the current season changes daily) and kept in data/sdv_cache/.

Writes data/nba/game_log.csv: one row per player per game played or sat (did_not_play) this season.

    python nba/fetch_game_logs.py
"""
from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import DATA, FRANCHISES, SDV_CACHE, bbref_year, current_season  # noqa: E402

RELEASES = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
ESPN_NAMES = {"LA Clippers": "Los Angeles Clippers"}


def download(tag: str, name: str) -> Path:
    SDV_CACHE.mkdir(parents=True, exist_ok=True)
    path = SDV_CACHE / name
    r = requests.get(f"{RELEASES}/{tag}/{name}", timeout=120)
    r.raise_for_status()
    path.write_bytes(r.content)
    return path


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", s)
    return re.sub(r"[^a-z]", "", s)


def main() -> None:
    season = current_season()
    y = bbref_year(season)
    box = pd.read_parquet(download("espn_nba_player_boxscores", f"player_box_{y}.parquet"))
    xwalk = pd.read_parquet(download("nba_crosswalk", f"nba_player_crosswalk_{y}.parquet"))
    players = pd.read_csv(DATA / "players.csv", dtype={"nba_id": str})

    by_name = {FRANCHISES[c][2]: c for c in FRANCHISES if FRANCHISES[c][2]}
    by_name["Charlotte Hornets"] = "CHO"
    code = lambda n: by_name.get(ESPN_NAMES.get(n, n))  # noqa: E731
    box["team"] = box["team_display_name"].map(code)
    box["opponent"] = box["opponent_team_display_name"].map(code)
    unmapped = sorted(set(box.loc[box.team.isna(), "team_display_name"]))
    if unmapped:
        raise ValueError(f"ESPN teams with no code: {unmapped}")
    if box.empty or box["opponent"].isna().any():
        raise ValueError("No NBA games or unmapped opponent")
    types = box["season_type"].map({2: "REG", 3: "POST", 5: "PLAYIN"})
    if types.isna().any():
        raise ValueError(f"Unrecognized season types: {box.loc[types.isna(), 'season_type'].unique()}")

    # ESPN id -> NBA Stats id -> Basketball-Reference id
    xwalk["espn_athlete_id"] = xwalk["espn_athlete_id"].astype(str)
    espn_to_nba = dict(xwalk.dropna(subset=["nba_player_id"]).drop_duplicates("espn_athlete_id")[["espn_athlete_id", "nba_player_id"]].astype(str).values)
    nba_to_pid = dict(players.dropna(subset=["nba_id"])[["nba_id", "pid"]].values)
    box["espn_id"] = box["athlete_id"].astype(str)
    box["pid"] = box["espn_id"].map(espn_to_nba).map(nba_to_pid)
    # fallback: normalized name (unique among this season's players)
    names = players.assign(k=players["player"].map(norm)).drop_duplicates("k", keep=False)
    by_norm = dict(names[["k", "pid"]].values)
    miss = box["pid"].isna()
    box.loc[miss, "pid"] = box.loc[miss, "athlete_display_name"].map(norm).map(by_norm)
    played = box[~box["did_not_play"].fillna(False)]
    unmatched = played.loc[played.pid.isna(), "athlete_display_name"].unique()
    print(f"Matched {played.pid.notna().mean():.1%} of player-games; unmatched players: {len(unmatched)}"
          + (f" ({', '.join(sorted(unmatched)[:10])})" if len(unmatched) else ""))

    if played.empty or len(unmatched):
        raise ValueError(f"Cannot replace NBA game log. Check player mappings: {unmatched}")

    out = pd.DataFrame({
        "pid": box["pid"], "season": season, "game_id": box["game_id"], "date": pd.to_datetime(box["game_date"]).dt.date.astype(str),
        "season_type": types,
        "team": box["team"], "opponent": box["opponent"], "home": box["home_away"].eq("home"),
        "started": box["starter"].fillna(False), "did_not_play": box["did_not_play"].fillna(False),
        "outcome": box["team_winner"].map({True: "W", False: "L"}),
        "points_for": box["team_score"], "points_against": box["opponent_team_score"],
        "minutes": box["minutes"], "pts": box["points"], "reb": box["rebounds"], "ast": box["assists"],
        "stl": box["steals"], "blk": box["blocks"], "tov": box["turnovers"],
        "fgm": box["field_goals_made"], "fga": box["field_goals_attempted"],
        "fg3m": box["three_point_field_goals_made"], "fg3a": box["three_point_field_goals_attempted"],
        "plus_minus": pd.to_numeric(box["plus_minus"].astype(str).str.replace("+", "", regex=False), errors="coerce"),
    })
    out = out.dropna(subset=["pid"]).sort_values(["pid", "date"])
    out.to_csv(DATA / "game_log.csv", index=False)
    last = out.loc[~out.did_not_play, "date"].max()
    print(f"Wrote data/nba/game_log.csv: {len(out):,} rows, {out.game_id.nunique()} games through {last}")


if __name__ == "__main__":
    main()
