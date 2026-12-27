import pytest

from nba.daily import season_stats, validate_logs


def test_league_tables_join_by_player_and_team():
    totals = {("player", code): {"games": "2", "pts": "40"} for code in ("BOS", "TOR")}
    advanced = {("player", "TOR"): {"games": "2", "ws": "1.1"},
                ("player", "BOS"): {"games": "2", "ws": "0.3"}}
    rows = list(season_stats(2026, "reg", totals, advanced))
    assert [(r["code"], r["ws"]) for r in rows] == [("BOS", .3), ("TOR", 1.1)]
    advanced["player", "TOR"]["games"] = "1"
    with pytest.raises(ValueError, match="games disagree"):
        list(season_stats(2026, "reg", totals, advanced))
    with pytest.raises(ValueError, match="players disagree"):
        list(season_stats(2026, "reg", totals, {}))


def test_bad_game_feeds_are_rejected():
    row = dict(pid="p", game_id="a", season="2026", did_not_play="False", season_type="REG")
    validate_logs([row], [row], 2026, 1)
    for bad in ([], [row, row], [dict(row, game_id="b")], [dict(row, season="2025")],
                [dict(row, did_not_play="True")]):
        with pytest.raises(ValueError):
            validate_logs([row], bad, 2026, 1)
    with pytest.raises(ValueError, match="out of sync"):
        validate_logs([row], [row], 2026, 2)
