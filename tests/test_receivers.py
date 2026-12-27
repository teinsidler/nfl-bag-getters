import json

import pytest

from build_receivers import OUT, pd, season


@pytest.mark.parametrize("pos,name,year,yards,cash", [
    ("wr", "Cooper Kupp", 2021, 1947, 13000000),
    ("te", "Travis Kelce", 2020, 1416, 9250000),
])
def test_snapshot(pos, name, year, yards, cash):
    data = json.loads(OUT.with_name(pos + ".json").read_text())
    rows = data["rows"]
    assert {r["year"] for r in rows} == set(range(2013, 2027))
    assert len({(r["id"], r["year"]) for r in rows}) == len(rows)
    assert all(r["targets"] > 0 and r["name"] for r in rows)
    row, = [r for r in rows if r["year"] == year and r["name"] == name]
    assert (row["receiving_yards"], row["cash"]) == (yards, cash)
    assert data["deals"][row["id"]]


def test_duplicate_season_rejected():
    frame = pd.DataFrame([dict(position="TE", targets=1, player_id="a")] * 2)
    with pytest.raises(ValueError, match="Invalid TE"):
        season(frame, "TE", 2025, {})
