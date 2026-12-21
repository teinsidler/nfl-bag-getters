"""Shared settings for the NBA pipeline: paths, seasons, franchises.

Seasons are keyed by the calendar year they start in, like the NFL side: 2026 is the
2026-27 season. Basketball-Reference names seasons by the year they end (NBA_2027), so
`bbref_year(2026) == 2027`.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "nba"                 # parsed CSVs (committed)
CACHE = ROOT / "data" / "bbref_html"         # raw Basketball-Reference pages (not committed)
SDV_CACHE = ROOT / "data" / "sdv_cache"      # sportsdataverse downloads (not committed)
DASHBOARD = ROOT / "data" / "dashboard" / "nba"

FIRST_SEASON = 1999  # 1999-00, the NBA season that started the same fall as the NFL side's first stats season


def current_season(today: dt.date | None = None) -> int:
    """The season in progress or most recently played: a new season counts from August."""
    today = today or dt.date.today()
    return today.year if today.month >= 8 else today.year - 1


def bbref_year(season: int) -> int:
    return season + 1


def label(season: int) -> str:
    """2026 -> '2026-27'."""
    return f"{season}-{str(season + 1)[-2:]}"


def season_from_label(text: str) -> int | None:
    """'2026-27' -> 2026; anything else -> None."""
    text = (text or "").strip()
    if len(text) == 7 and text[4] == "-" and text[:4].isdigit():
        return int(text[:4])
    return None


# Franchises by today's nickname. Each Basketball-Reference team code (and the full team
# names used in salary tables) maps to the franchise that holds that history, following the
# NBA's own lineage: the 1988-2002 Charlotte Hornets belong to today's Hornets, the New
# Orleans Hornets to the Pelicans, the SuperSonics to the Thunder.
FRANCHISES = {
    # code: (franchise nickname, nickname at the time, full name at the time)
    "ATL": ("Hawks", "Hawks", "Atlanta Hawks"),
    "BOS": ("Celtics", "Celtics", "Boston Celtics"),
    "BRK": ("Nets", "Nets", "Brooklyn Nets"),
    "NJN": ("Nets", "Nets", "New Jersey Nets"),
    "CHO": ("Hornets", "Hornets", "Charlotte Hornets"),
    "CHA": ("Hornets", "Bobcats", "Charlotte Bobcats"),
    "CHH": ("Hornets", "Hornets", "Charlotte Hornets"),
    "CHI": ("Bulls", "Bulls", "Chicago Bulls"),
    "CLE": ("Cavaliers", "Cavaliers", "Cleveland Cavaliers"),
    "DAL": ("Mavericks", "Mavericks", "Dallas Mavericks"),
    "DEN": ("Nuggets", "Nuggets", "Denver Nuggets"),
    "DET": ("Pistons", "Pistons", "Detroit Pistons"),
    "GSW": ("Warriors", "Warriors", "Golden State Warriors"),
    "HOU": ("Rockets", "Rockets", "Houston Rockets"),
    "IND": ("Pacers", "Pacers", "Indiana Pacers"),
    "LAC": ("Clippers", "Clippers", "Los Angeles Clippers"),
    "LAL": ("Lakers", "Lakers", "Los Angeles Lakers"),
    "MEM": ("Grizzlies", "Grizzlies", "Memphis Grizzlies"),
    "VAN": ("Grizzlies", "Grizzlies", "Vancouver Grizzlies"),
    "MIA": ("Heat", "Heat", "Miami Heat"),
    "MIL": ("Bucks", "Bucks", "Milwaukee Bucks"),
    "MIN": ("Timberwolves", "Timberwolves", "Minnesota Timberwolves"),
    "NOP": ("Pelicans", "Pelicans", "New Orleans Pelicans"),
    "NOH": ("Pelicans", "Hornets", "New Orleans Hornets"),
    "NOK": ("Pelicans", "Hornets", "New Orleans/Oklahoma City Hornets"),
    "NYK": ("Knicks", "Knicks", "New York Knicks"),
    "OKC": ("Thunder", "Thunder", "Oklahoma City Thunder"),
    "SEA": ("Thunder", "SuperSonics", "Seattle SuperSonics"),
    "ORL": ("Magic", "Magic", "Orlando Magic"),
    "PHI": ("76ers", "76ers", "Philadelphia 76ers"),
    "PHO": ("Suns", "Suns", "Phoenix Suns"),
    "POR": ("Trail Blazers", "Trail Blazers", "Portland Trail Blazers"),
    "SAC": ("Kings", "Kings", "Sacramento Kings"),
    "SAS": ("Spurs", "Spurs", "San Antonio Spurs"),
    "TOR": ("Raptors", "Raptors", "Toronto Raptors"),
    "UTA": ("Jazz", "Jazz", "Utah Jazz"),
    "WAS": ("Wizards", "Wizards", "Washington Wizards"),
}
MULTI_TEAM = {"TOT", "2TM", "3TM", "4TM", "5TM"}  # season-total rows for players who changed teams


def code_for_name(full_name: str, season: int) -> str | None:
    """Team code for a full team name as Basketball-Reference writes it in a given season."""
    name = " ".join((full_name or "").split())
    matches = [c for c, (_, _, n) in FRANCHISES.items() if n == name]
    if len(matches) <= 1:
        return matches[0] if matches else None
    # "Charlotte Hornets" is CHH before 2002-03 and CHO from 2014-15
    if name == "Charlotte Hornets":
        return "CHH" if season < 2002 else "CHO"
    return matches[0]
