"""Build WR and TE snapshots from the same cached nflverse releases as RB."""
import argparse

from build_rb import BASE, CACHE, OUT, URL, histories, history_rows, latest, pd, read, save

FIELDS = (
    "games targets receptions receiving_yards receiving_tds receiving_first_downs "
    "receiving_air_yards receiving_yards_after_catch receiving_epa receiving_20"
).split()


def season(frame, position, year, pay):
    group = frame[(frame.position == position) & (frame.targets > 0)]
    if (group.empty or group.player_id.isna().any() or group.player_id.duplicated().any()
            or not group.season.eq(year).all() or not group.season_type.eq("REG").all()):
        raise ValueError(f"Invalid {position} cohort in {year}")
    rows = []
    for r in group.itertuples():
        record = {k: round(float(getattr(r, k)), 5) if pd.notna(getattr(r, k)) else None
                  for k in FIELDS}
        record.update(id=r.player_id, name=r.player_display_name or r.player_name,
                      team=r.recent_team, year=year)
        record.update(pay.get((r.player_id, year), {}))
        rows.append(record)
    for key in ("cash", "cap"):
        count = sum((r.get(key) or 0) > 0 for r in rows)
        if count < 0.8 * len(rows):
            raise ValueError(f"{position} {year} {key} coverage {count}/{len(rows)}")
    return rows


def main(refresh=False, current_only=False):
    CACHE.mkdir(exist_ok=True)
    contracts = read(BASE + "contracts/historical_contracts.parquet", refresh)
    players = read(BASE + "players/players.parquet", refresh)
    positions = ("WR", "TE")
    # Players may change positions between signing and playing.
    costs = {}
    fallback, other = histories(contracts, players, positions)
    for p in positions:
        pay, deals = histories(contracts, players, p)
        costs[p] = (fallback | pay, other | deals)
    last = latest()
    rows = {p: history_rows(OUT.with_name(p.lower() + ".json"), last) if current_only else []
            for p in positions}
    for year in range(last if current_only else 2013, last + 1):
        frame = read(URL.format(year=year), refresh)
        for p in positions:
            rows[p].extend(season(frame, p, year, costs[p][0]))
    for p in positions:
        save(OUT.with_name(p.lower() + ".json"), rows[p], costs[p][1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--current", action="store_true")
    args = parser.parse_args()
    main(args.refresh, args.current)
