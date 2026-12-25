import json
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parents[1] / "data/dashboard/rb.json").read_text())
ROWS = DATA["rows"]


def test_rb_snapshot():
    assert len({(r["id"], r["year"]) for r in ROWS}) == len(ROWS)
    assert {r["year"] for r in ROWS} == set(range(2013, 2026))
    for year in range(2013, 2026):
        cohort = [r for r in ROWS if r["year"] == year]
        for key in ("cash", "cap"):
            assert sum((r.get(key) or 0) > 0 for r in cohort) >= .8 * len(cohort)
    for r in ROWS:
        assert r["touches"] == r["carries"] + r["receptions"]
        assert r["scrimmage_yards"] == r["rushing_yards"] + r["receiving_yards"]
        assert r["carries"] + r["targets"] > 0
        if r["total_epa"] is not None:
            assert abs(r["total_epa"] / (r["carries"] + r["targets"]) - r["epa_per_opportunity"]) < .000011


def test_annual_cost_and_renegotiation():
    pid = "00-0034844"
    row, = [r for r in ROWS if r["id"] == pid and r["year"] == 2024]
    assert (row["cash"], row["cap"], row["scrimmage_yards"]) == (15000000, 3800000, 2283)
    assert round(row["cap"] / row["scrimmage_yards"]) == 1664
    assert any(d["year"] == 2023 and d.get("status") == "Renegotiated" for d in DATA["deals"][pid])
