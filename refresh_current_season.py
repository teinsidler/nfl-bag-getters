"""Refresh the current NFL season from free bulk releases, preserving older seasons."""
import json
import subprocess
import sys
from pathlib import Path

from build_rb import BASE, read
from fetch_qb_stats import CACHE, current_season, pd
from fetch_qb_wins import load_games
from refresh_guard import protect

ROOT = Path(__file__).parent
DATA = ROOT / "data"
DASH = DATA / "dashboard"


def align(games, weekly, plays, stats, year):
    """A final score can arrive before its player stats. Defer that game."""
    covered = set(weekly.game_id)
    if not covered or covered != set(plays.game_id.dropna()):
        raise ValueError("Weekly and play-by-play game sets disagree")
    active = games.season.eq(year)
    final = games[active & games.result.notna()]
    if not covered.issubset(set(final.game_id)):
        raise ValueError("Game logs lack matching final scores")
    pending = final[~final.game_id.isin(covered)]
    if not pending.empty and pending.gameday.min() < final[final.game_id.isin(covered)].gameday.max():
        raise ValueError("Missing earlier games")
    attempts = weekly[weekly.season_type == "REG"].groupby("player_id").attempts.sum()
    for row in stats[stats.season == year].itertuples():
        if row.attempts != attempts.get(row.player_id, 0):
            raise ValueError(f"Season and weekly attempts disagree for {row.player_id}")
    games = games.copy()
    games.loc[active & ~games.game_id.isin(covered), "result"] = float("nan")
    return games


def run(*args):
    print("Running", *args, flush=True)
    subprocess.run([sys.executable, *args], check=True, cwd=ROOT)


def main():
    year = current_season()
    previous = json.loads((DASH / "meta.json").read_text())["rows"][0]
    with protect(DATA):
        run("fetch_qb_stats.py", "--current")
        run("fetch_qb_pbp_stats.py", "--current", "--refresh")
        run("fetch_weekly.py")
        games = align(load_games(True), pd.read_csv(DATA / "qb_week_games.csv"),
                      pd.read_parquet(CACHE / "pbp" / f"play_by_play_{year}.parquet", columns=["game_id"]),
                      pd.read_csv(DATA / "qb_season_stats.csv"), year)
        games.to_csv(CACHE / "games.csv", index=False)
        run("fetch_qb_wins.py")
        run("build_dashboard_data.py")
        meta = json.loads((DASH / "meta.json").read_text())["rows"][0]
        if meta["through_season"] != year or meta["through_date"] < previous["through_date"]:
            raise ValueError("Stale NFL data")
        # Download once for all three skill positions. QB profiles use curated OTC tables.
        read(BASE + "contracts/historical_contracts.parquet", True)
        read(BASE + "players/players.parquet", True)
        run("build_rb.py", "--current")
        run("build_receivers.py", "--current")
        run("build_value.py")
        run("build_site.py")


if __name__ == "__main__":
    main()
