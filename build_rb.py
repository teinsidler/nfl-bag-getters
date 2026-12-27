"""Build RB data from cached nflverse releases. Pass --refresh for updated bulk files."""
import argparse
import json
import math
from pathlib import Path

from fetch_qb_stats import CACHE, RB, URL, pd, position_rows

OUT = Path(__file__).parent / "data/dashboard/rb.json"
BASE = "https://github.com/nflverse/nflverse-data/releases/download/"
FIELDS = "games carries rushing_yards targets receptions receiving_yards touches scrimmage_yards total_tds first_downs fumbles_lost total_epa epa_per_opportunity".split()


def read(url, refresh):
    path = CACHE / url.split("/")[-1]
    if refresh or not path.exists():
        import requests
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        tmp = path.with_suffix(".download")
        tmp.write_bytes(response.content)
        frame = pd.read_parquet(tmp)
        if frame.empty:
            raise ValueError(path)
        tmp.replace(path)
        return frame
    return pd.read_parquet(path)


def dollars(value):
    if value is None or not math.isfinite(value) or value < 0:
        return None
    return round(value * 1_000_000)


def histories(contracts, players, position="RB"):
    links = {}
    for row in players.dropna(subset=["otc_id", "gsis_id"]).itertuples():
        links.setdefault(int(row.otc_id), set()).add(row.gsis_id)
    pay, deals = {}, {}
    matched = contracts[contracts.position.isin([position] if isinstance(position, str) else position)]
    groups = {}
    for otc, group in matched.groupby("otc_id"):
        if group.season_history.dropna().empty and not group.year_signed.gt(0).any():
            continue
        ids = set(group.gsis_id.dropna()) | links.get(int(otc), set())
        if len(ids) != 1:
            continue
        pid = ids.pop()
        groups.setdefault(pid, []).append((otc, group))
    for pid, candidates in groups.items():
        if len(candidates) != 1:
            if position == "RB":
                raise ValueError(f"Multiple OTC IDs for {pid}")
            print(f"Skipping ambiguous contract IDs for {pid}")
            continue
        otc, group = candidates[0]
        # Each deal repeats the player's complete annual history.
        histories_available = group.season_history.dropna()
        if not histories_available.empty:
            for h in histories_available.iloc[0]:
                if not str(h["year"]).isdigit():
                    continue
                key = (pid, int(h["year"]))
                if key in pay:
                    raise ValueError(f"Duplicate annual pay {key}")
                pay[key] = dict(cash=dollars(h["cash_paid"]), cap=dollars(h["cap_number"]),
                                payer=h["team"], otc=int(otc))
        deals[pid] = [dict(year=int(c.year_signed), team=c.team, years=c.years,
                           value=dollars(c.value), apy=dollars(c.apy), guaranteed=dollars(c.guaranteed))
                      for c in group.dropna(subset=["year_signed","team","years"]).itertuples()
                      if c.year_signed > 0 and c.years > 0]
        details = group.contract_history.dropna()
        if not details.empty:
            for deal in deals[pid]:
                for h in details.iloc[0]:
                    if (h["year_signed"], h["team"], dollars(h["total"]), dollars(h["guarantees"])) == (
                            deal["year"], deal["team"], deal["value"], deal["guaranteed"]):
                        deal.update(kind=h["contract_type"], status=h["status"])
                        break
    return pay, deals


def latest():
    meta = json.loads(OUT.with_name("meta.json").read_text())["rows"][0]
    if meta["current_season"] != meta["through_season"]:
        raise ValueError("Schedule and contracts disagree on season")
    return meta["through_season"]


def history_rows(path, year):
    prior = json.loads(path.read_text())["rows"]
    return [row for row in prior if row["year"] < year]


def main(refresh=False, current_only=False):
    CACHE.mkdir(exist_ok=True)
    pay, deals = histories(read(BASE+"contracts/historical_contracts.parquet",refresh),
                           read(BASE+"players/players.parquet",refresh))
    last = latest()
    rows = history_rows(OUT, last) if current_only else []
    for year in range(last if current_only else 2013, last + 1):
        df = position_rows(read(URL.format(year=year),refresh), RB)
        if df.player_id.duplicated().any() or not df.season.eq(year).all():
            raise ValueError(year)
        for r in df.itertuples():
            record = {k: round(float(getattr(r,k)),5) if pd.notna(getattr(r,k)) else None for k in FIELDS}
            record.update(id=r.player_id, name=r.player_name, team=r.team, year=year)
            record.update(pay.get((r.player_id,year), {}))
            rows.append(record)
    for year in range(2013,last + 1):
        cohort = [r for r in rows if r["year"] == year]
        count = sum(bool(r.get("cash")) for r in cohort)
        print(year,count,len(cohort))
        if not cohort or min(count,sum(bool(r.get("cap")) for r in cohort)) < .8*len(cohort):
            raise ValueError(f"Low coverage {year}")
    save(OUT, rows, deals)


def save(path, rows, deals):
    ids = {r["id"] for r in rows}
    payload = dict(rows=rows,deals={k:v for k,v in deals.items() if k in ids})
    if path.exists():
        old = json.loads(path.read_text())
        def paid(records):
            return {(r["id"],r["year"]) for r in records if r.get("cash")}
        lost = paid(old["rows"]) - paid(rows)
        if lost:
            raise ValueError(f"Review {len(lost)} lost cash records before replacing the snapshot")
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload,allow_nan=False,separators=(",",":")))
    tmp.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh",action="store_true")
    parser.add_argument("--current", action="store_true")
    args = parser.parse_args()
    main(args.refresh, args.current)
