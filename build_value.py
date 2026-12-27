"""Offline, standard-library NFL value scoring. Run after the position builds."""
import json
from itertools import groupby
from pathlib import Path

DATA = Path(__file__).parent / "data" / "dashboard"
RULES = {
    "QB": ("seasons", "attempts", 200, "total_epa"),
    "RB": ("rb", "touches", 100, "total_epa"),
    "WR": ("wr", "targets", 50, "receiving_epa"),
    "TE": ("te", "targets", 30, "receiving_epa"),
}


def percentiles(values):
    """Average tied ranks, with endpoints at zero and 100."""
    result = {}
    start = 0
    for value, items in groupby(sorted(values)):
        size = len(list(items))
        result[value] = (100 * (start + (size - 1) / 2) / (len(values) - 1)
                         if len(values) > 1 else 50)
        start += size
    return result


def score(rows, cost):
    peers = [r for r in rows if (r[cost] or 0) > 0 and r["epa"] is not None]
    production = percentiles([r["epa"] for r in peers])
    expense = percentiles([r[cost] for r in peers])
    for r in peers:
        a, b = production[r["epa"]], expense[r[cost]]
        r[cost + "_rank"] = dict(output=round(a, 2), price=round(b, 2),
                                gap=round(a - b, 2))
    return len(peers)


def build():
    last = json.loads((DATA / "meta.json").read_text())["rows"][0]["through_season"]
    rows = []
    seen = set()
    for pos, (source, volume, floor, metric) in RULES.items():
        records = json.loads((DATA / (source + ".json")).read_text())["rows"]
        for year in range(2013, last + 1):
            cohort = []
            for r in records:
                if r["year"] != year or (r[volume] or 0) < floor:
                    continue
                qb = pos == "QB"
                pid = r["gsis_id" if qb else "id"]
                if not pid or (pid, year) in seen:
                    raise ValueError((pid, year))
                seen.add((pid, year))
                cohort.append(dict(id=pid, pos=pos, year=year, name=r["player" if qb else "name"],
                                   team=r["stats_team" if qb else "team"], epa=r[metric],
                                   volume=int(r[volume]), cash=r.get("cash_paid" if qb else "cash"),
                                   cap=r.get("cap_number" if qb else "cap")))
            for cost in ("cash", "cap"):
                if score(cohort, cost) < max(2, len(cohort) * .8):
                    raise ValueError((pos, year, cost))
            rows.extend(cohort)
    return rows


if __name__ == "__main__":
    (DATA / "value.json").write_text(json.dumps(build(), allow_nan=False, separators=(",", ":")))
