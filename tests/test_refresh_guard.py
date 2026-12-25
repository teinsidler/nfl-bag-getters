import csv
from pathlib import Path

import pytest

from refresh_guard import protect, rows, validate

DATA = Path(__file__).resolve().parents[1] / "data"


def test_nfl_coverage():
    validate(DATA / "dashboard", False)


def test_nba_coverage_and_game_totals():
    directory = DATA / "dashboard/nba"
    validate(directory, True)
    with (DATA / "nba/game_log.csv").open() as f:
        games = list(csv.DictReader(f))
    assert len({(g["pid"], g["game_id"]) for g in games}) == len(games)
    assert len({g["game_id"] for g in games}) == rows(directory, "meta")[0]["through_games"]
    assert len(games) == len(rows(directory, "game_log"))


@pytest.mark.parametrize("nba", [True, False])
def test_failed_refresh_restores_tables(tmp_path, nba):
    source = tmp_path / "nba" if nba else tmp_path
    source.mkdir(exist_ok=True)
    original = source / "stats.csv"
    original.write_text("previous")
    extra = source / "partial.csv"
    with pytest.raises(SystemExit):
        with protect(tmp_path, nba):
            original.write_text("bad")
            extra.touch()
            raise SystemExit(2)
    assert original.read_text() == "previous"
    assert not extra.exists()


def test_partial_history_rolls_back_even_after_successful_exit(tmp_path):
    import json
    import shutil

    directory = tmp_path / "dashboard"
    directory.mkdir()
    for name in ("meta", "players", "seasons"):
        shutil.copy2(DATA / "dashboard" / f"{name}.json", directory)
    path = directory / "seasons.json"
    previous = path.read_bytes()
    with pytest.raises(ValueError, match="historical rows"):
        with protect(tmp_path):
            payload = json.loads(previous)
            payload["rows"].pop(0)
            path.write_text(json.dumps(payload))
    assert path.read_bytes() == previous
