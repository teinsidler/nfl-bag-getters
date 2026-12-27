import json

from build_value import DATA, build, percentiles, score


def test_tied_and_negative_epa():
    assert percentiles([-10, -5, -5, 1]) == {-10: 0, -5: 50, 1: 100}
    assert percentiles([0]) == {0: 50}


def test_cost_eligibility():
    rows = [dict(epa=10, cap=1, cash=3), dict(epa=-5, cap=2, cash=2),
            dict(epa=20, cap=None, cash=1), dict(epa=None, cap=3, cash=0)]
    assert score(rows, "cap") == 2
    assert score(rows, "cash") == 3
    assert rows[0]["cap_rank"]["gap"] == 100
    assert rows[0]["cash_rank"]["gap"] == -50
    assert "cap_rank" not in rows[2]
    assert "cash_rank" not in rows[3]


def test_snapshot_and_peer_groups():
    rows = build()
    assert rows == json.loads((DATA / "value.json").read_text())
    for year in range(2013, 2027):
        for pos in ("QB", "RB", "WR", "TE"):
            group = [r for r in rows if r["year"] == year and r["pos"] == pos]
            for cost in ("cap", "cash"):
                peers = [r for r in group if r["epa"] is not None and (r[cost] or 0) > 0]
                assert len(peers) > 1
                for r in peers:
                    def rank(key):
                        return sum((p[key] < r[key]) - (p[key] > r[key]) for p in peers)
                    gap = 50 * (rank("epa") - rank(cost)) / (len(peers) - 1)
                    assert abs(r[cost + "_rank"]["gap"] - gap) <= .005001
