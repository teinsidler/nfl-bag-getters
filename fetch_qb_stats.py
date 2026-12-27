"""Pull regular-season NFL stats. Default QB; --position rb writes a separate pilot CSV.

Source: nflverse season-level player stats files
(github.com/nflverse/nflverse-data, release "stats_player", stats_player_reg_<year>).

Coverage note: nflverse player stats come from play-by-play data, which starts in
1999. Seasons 1983-1998 aren't available from this source.

Output: data/qb_season_stats.csv (incl. fumbles, fumbles_lost and turnovers = INT + fumbles lost)
"""
import argparse
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from nfl_positions import POSITIONS, QB, RB

START_YEAR = 1999  # earliest season nflverse has (requested range started at 1983)
OUT = Path(__file__).parent / "data" / "qb_season_stats.csv"
URL = (
    "https://github.com/nflverse/nflverse-data/releases/download/"
    "stats_player/stats_player_reg_{year}.parquet"
)

# nflverse column -> output column
RENAMES = {
    "player_display_name": "player_name",  # full name ("Patrick Mahomes", not "P.Mahomes")
    "recent_team": "team",
    "passing_interceptions": "interceptions",
    "sacks_suffered": "sacks",
    "sack_yards_lost": "sack_yards",
    "fumbles_total": "fumbles",  # every fumble, incl. fumbled snaps (not just sack/rush/catch)
    "fumbles_lost_total": "fumbles_lost",
}
ID_COLS = ["player_id", "player_name", "position", "team", "season", "season_type", "headshot_url"]
CACHE = Path(__file__).parent / "data" / "nflverse_cache"


def current_season() -> int:
    today = date.today()
    return today.year if today.month >= 9 else today.year - 1


def add_rate_stats(df: pd.DataFrame) -> pd.DataFrame:
    att = df["attempts"].replace(0, np.nan)
    df["completion_pct"] = (100 * df["completions"] / att).round(1)
    df["yards_per_attempt"] = (df["passing_yards"] / att).round(2)
    df["td_pct"] = (100 * df["passing_tds"] / att).round(1)
    df["int_pct"] = (100 * df["interceptions"] / att).round(1)

    # NFL passer rating: each component clamped to [0, 2.375]
    clamp = lambda s: s.clip(lower=0, upper=2.375)
    a = clamp((df["completions"] / att - 0.3) * 5)
    b = clamp((df["passing_yards"] / att - 3) * 0.25)
    c = clamp(df["passing_tds"] / att * 20)
    d = clamp(2.375 - df["interceptions"] / att * 25)
    df["passer_rating"] = ((a + b + c + d) / 6 * 100).round(1)

    # turnovers: interceptions plus fumbles lost (all kinds)
    df["turnovers"] = df["interceptions"] + df["fumbles_lost"]
    return df


def position_rows(df, position):
    """Select by opportunity, including backs with targets but no catches."""
    df = df.drop(columns=["player_name"]).rename(columns=RENAMES)
    active = df[list(position.opportunities)].fillna(0).gt(0).any(axis=1)
    out = df.loc[df.position.eq(position.code) & active, ID_COLS + list(position.stats)].copy()
    if out.empty or out.player_id.isna().any() or not out.season_type.eq("REG").all():
        raise ValueError(f"Invalid or missing {position.code} stats")
    if position == RB:
        out["touches"] = out.carries.fillna(0) + out.receptions.fillna(0)
        out["opportunities"] = out.carries.fillna(0) + out.targets.fillna(0)
        for label, stat in [("scrimmage_yards", "yards"), ("total_tds", "tds"),
                            ("first_downs", "first_downs"), ("total_epa", "epa")]:
            rush = out["rushing_" + stat].where(out.carries.fillna(0) > 0, 0)
            rec = out["receiving_" + stat].where(out.targets.fillna(0) > 0, 0)
            out[label] = rush + rec
        out["epa_per_opportunity"] = out.total_epa / out.opportunities
    return out


def main(position=QB, current_only=False) -> None:
    target = OUT.with_name(position.filename)
    frames = []
    CACHE.mkdir(parents=True, exist_ok=True)
    for year in range(current_season() if current_only else START_YEAR, current_season() + 1):
        cached = CACHE / f"stats_player_reg_{year}.parquet"
        try:
            # past seasons don't change, so reuse a cached copy; always refetch the current one
            src = cached if cached.exists() and year < current_season() else URL.format(year=year)
            df = pd.read_parquet(src)
        except Exception as e:
            raise RuntimeError(f"Missing NFL stats for {year}; keeping previous CSV") from e
        if df.empty or not df["season"].eq(year).all():
            raise ValueError(f"Invalid stats for {year}")
        if src != cached:
            tmp = cached.with_suffix(".tmp")
            df.to_parquet(tmp, index=False)
            tmp.replace(cached)
        frames.append(position_rows(df, position))
        print(f"{year}: {len(frames[-1])} {position.code}s")

    out = pd.concat(frames, ignore_index=True)
    if position == QB:
        out = add_rate_stats(out)
    if current_only:
        prior = pd.read_csv(target)
        out = pd.concat([prior[prior.season < current_season()], out], ignore_index=True)
    if out.duplicated(["player_id", "season"]).any():
        raise ValueError("duplicate player-seasons")
    out = out.sort_values(["season", position.sort_stat], ascending=[True, False])
    target.parent.mkdir(exist_ok=True)
    out.to_csv(target, index=False)
    print(f"\nWrote {len(out)} rows ({out.season.min()}-{out.season.max()}, "
          f"{out.player_id.nunique()} {position.code}s) to {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--position", type=str.lower, choices=POSITIONS, default="qb")
    parser.add_argument("--current", action="store_true")
    args = parser.parse_args()
    main(POSITIONS[args.position], args.current)
