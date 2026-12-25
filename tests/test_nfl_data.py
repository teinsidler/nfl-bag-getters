"""Checks on the NFL site data: a quarterback's pay and stats must not come apart.

    pytest tests/test_nfl_data.py
"""
import csv
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


def rows(name):
    return json.loads((DATA / "dashboard" / f"{name}.json").read_text())["rows"]


def test_one_season_row_per_quarterback_and_year():
    keys = [(s["player_url"], s["year"]) for s in rows("seasons")]
    assert len(keys) == len(set(keys))


def test_paid_starters_have_a_season_row():
    """A QB who started and was paid that year must have a season, even if released mid-season."""
    url = {p["gsis_id"]: p["player_url"] for p in rows("players") if p["gsis_id"]}
    have = {(s["player_url"], s["year"]) for s in rows("seasons")}
    dead_paid = {(d["player_url"], d["year"]) for d in rows("dead_money") if (d["cash_paid"] or 0) > 0 and d["played_role"]}
    with open(DATA / "qb_game_starts.csv") as f:
        started = {(url.get(r["player_id"]), int(r["season"])) for r in csv.DictReader(f)}
    assert not (started & dead_paid) - have


def test_no_injected_text():
    for name in ("players", "contracts", "seasons", "dead_money"):
        assert "SLEEP(" not in json.dumps(rows(name))
