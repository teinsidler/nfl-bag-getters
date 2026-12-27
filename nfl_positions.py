"""Position registry and validated contract-to-stat identities. No network access."""
import csv
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Position:
    code: str
    opportunities: tuple[str, ...]
    sort_stat: str
    stats: tuple[str, ...]

    @property
    def filename(self):
        return f"{self.code.lower()}_season_stats.csv"


RUSH = ("carries", "rushing_yards", "rushing_tds", "rushing_fumbles", "rushing_fumbles_lost",
        "rushing_first_downs", "rushing_epa", "rushing_2pt_conversions")
QB = Position("QB", ("attempts",), "passing_yards", (
    "games", "completions", "attempts", "passing_yards", "passing_tds", "interceptions",
    "sacks", "sack_yards", "sack_fumbles", "sack_fumbles_lost",
    "passing_air_yards", "passing_yards_after_catch", "passing_first_downs",
    "passing_epa", "passing_cpoe", "passing_2pt_conversions", "pacr",
    *RUSH, "fumbles", "fumbles_lost", "fantasy_points", "fantasy_points_ppr",
))
RB = Position("RB", ("carries", "targets"), "scrimmage_yards", (
    "games", *RUSH, "targets", "receptions", "receiving_yards", "receiving_tds",
    "receiving_first_downs", "receiving_epa", "fumbles", "fumbles_lost",
))
POSITIONS = {p.code.lower(): p for p in (QB, RB)}


def player_index(data: Path, positions=("qb",)):
    """One identity per numeric OTC ID, even if a slug or position changes.

    GSIS and PFR are optional external keys. Unmatched players keep a unique
    contract identity and never join to another player by display name.
    """
    players, by_gsis, by_pfr = {}, {}, {}
    for position in positions:
        code = POSITIONS[position].code
        with (data / f"{position}_players.csv").open(newline="") as stream:
            for row in csv.DictReader(stream):
                url = row["player_url"].strip()
                match = re.fullmatch(r"https?://(?:www\.)?overthecap\.com/player/[^/]+/(\d+)/?", url)
                if not match:
                    raise ValueError(f"Invalid OTC player URL: {url}")
                key = "otc:" + str(int(match[1]))
                player = players.setdefault(key, dict(nfl_id=key, gsis_id=None, pfr_id=None, urls={}))
                if code in player["urls"]:
                    raise ValueError(f"Duplicate {code} identity {key}")
                player["urls"][code] = url
                gsis = row["gsis_id"].strip()
                if gsis:
                    if player["gsis_id"] not in (None, gsis) or by_gsis.setdefault(gsis, key) != key:
                        raise ValueError(f"Conflicting GSIS identity {gsis} for {key}")
                    player["gsis_id"] = gsis

    for position in positions:
        path = data / f"{position}_pfr_ids.csv"
        if not path.exists():
            continue
        with path.open(newline="") as stream:
            for row in csv.DictReader(stream):
                gsis, pfr = row["gsis_id"].strip(), row["pfr_id"].strip()
                if gsis not in by_gsis or not pfr:
                    continue
                player = players[by_gsis[gsis]]
                if player["pfr_id"] not in (None, pfr) or by_pfr.setdefault(pfr, gsis) != gsis:
                    raise ValueError(f"Conflicting PFR identity {pfr} for {gsis}")
                player["pfr_id"] = pfr
    return players
