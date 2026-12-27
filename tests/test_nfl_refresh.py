import json
from pathlib import Path

import pandas as pd
import pytest

from refresh_current_season import align

DATA = Path(__file__).resolve().parents[1] / "data/dashboard"


def test_late_game_waits_for_player_data():
    games = pd.DataFrame(dict(game_id=["a", "b"], season=[2026]*2,
                              gameday=["2026-12-25", "2026-12-26"], result=[3, 5]))
    weekly = pd.DataFrame([dict(game_id="a", player_id="qb", attempts=25, season_type="REG")])
    stats = pd.DataFrame([dict(player_id="qb", attempts=25, season=2026)])
    aligned = align(games, weekly, weekly, stats, 2026)
    assert aligned.result.notna().tolist() == [True, False]
    with pytest.raises(ValueError, match="game sets"):
        align(games, weekly, games, stats, 2026)
    with pytest.raises(ValueError, match="attempts"):
        align(games, weekly, weekly, stats.assign(attempts=27), 2026)


def test_2026_coverage():
    meta = json.loads((DATA / "meta.json").read_text())["rows"][0]
    assert meta["current_season"] == meta["through_season"] == 2026
    scores = json.loads((DATA / "value.json").read_text())
    for pos in ("QB", "RB", "WR", "TE"):
        group = [r for r in scores if r["year"] == 2026 and r["pos"] == pos]
        assert len(group) >= 20
        assert sum("cash_rank" in r and "cap_rank" in r for r in group) >= .8 * len(group)
