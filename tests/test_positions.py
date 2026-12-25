import csv
from pathlib import Path

import pytest

from nfl_positions import QB, RB, player_index

DATA = Path(__file__).resolve().parents[1] / "data"


def test_current_identity_parity():
    with (DATA / "qb_players.csv").open() as stream:
        expected = {r["player_url"]: r["gsis_id"] or None for r in csv.DictReader(stream)}
    players = player_index(DATA)
    assert {p["urls"]["QB"]: p["gsis_id"] for p in players.values()} == expected
    with (DATA / "qb_pfr_ids.csv").open() as stream:
        pfr = {r["gsis_id"]: r["pfr_id"] for r in csv.DictReader(stream)}
    assert all(p["pfr_id"] == pfr.get(p["gsis_id"]) for p in players.values())


def test_one_player_two_positions_and_unknowns(tmp_path):
    header = "player_url,gsis_id\n"
    prefix = "https://overthecap.com/player/"
    (tmp_path / "qb_players.csv").write_text(header + prefix + "old/1/,a\n" + prefix + "other/2/,\n")
    rb = tmp_path / "rb_players.csv"
    rb.write_text(header + prefix + "new/1/,a\n")
    players = player_index(tmp_path, ("qb", "rb"))
    assert set(players["otc:1"]["urls"]) == {"QB", "RB"}
    assert players["otc:2"]["gsis_id"] is None
    for identity in ("new/1/,b", "another/3/,a"):
        rb.write_text(header + prefix + identity + "\n")
        with pytest.raises(ValueError, match="Conflicting GSIS"):
            player_index(tmp_path, ("qb", "rb"))


def test_position_split_and_production():
    pd = pytest.importorskip("pandas")
    from fetch_qb_stats import ID_COLS, RENAMES, add_rate_stats, position_rows

    fields = set(ID_COLS) | set(QB.stats) | set(RB.stats)
    sample = dict.fromkeys(fields, 0)
    sample.update(season=2025, season_type="REG", position="RB")
    frame = pd.DataFrame([
        dict(sample, position="QB", player_id="q", attempts=10, completions=6, passing_yards=90),
        dict(sample, position="QB", player_id="backup"),
        dict(sample, player_id="back", carries=5, rushing_yards=25, targets=3, receptions=2,
             receiving_yards=20, rushing_epa=-1, receiving_epa=3),
        dict(sample, player_id="target", targets=1, receiving_epa=-1, rushing_epa=None),
        dict(sample, player_id="unknown", carries=1, rushing_epa=None),
        dict(sample, player_id="inactive"),
    ]).rename(columns={v: k for k, v in RENAMES.items()})
    frame["player_name"] = "abbr"
    qb = add_rate_stats(position_rows(frame, QB))
    assert list(qb.columns) == (DATA / QB.filename).read_text().splitlines()[0].split(",")
    assert qb.player_id.tolist() == ["q"]
    assert qb.iloc[0].yards_per_attempt == 9
    rb = position_rows(frame, RB).set_index("player_id")
    assert set(rb.index) == {"back", "target", "unknown"}
    assert rb.loc["back", ["scrimmage_yards", "touches", "opportunities", "epa_per_opportunity"]].tolist() == [45, 7, 8, .25]
    assert rb.loc["target", "total_epa"] == -1
    assert pd.isna(rb.loc["unknown", "total_epa"])
