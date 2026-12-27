"""Daily incremental NBA build using committed history, not a full HTML archive."""
import csv
import datetime as dt
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import DATA, FRANCHISES, ROOT, current_season, bbref_year
from fetch_bbref import Fetcher, player_path
from parse_bbref import (ADV_KEYS, STAT_KEYS, num, page, parse_cap, parse_payrolls,
                         parse_season, player_from_cache, rows, write)

sys.path.insert(0, str(ROOT))
from refresh_guard import protect


def read(name):
    with (DATA / name).open(newline="") as f:
        return list(csv.DictReader(f))


def league_table(path):
    soup = page(path)
    if not soup or not soup.table:
        raise ValueError(f"Missing league table: {path}")
    result = {}
    for row in rows(soup.table):
        code = row.get("team_name_abbr")
        if not code or code.endswith("TM") or code == "TOT":
            continue
        key = (row["_id"], code)
        if code not in FRANCHISES or key in result:
            raise ValueError(f"Unexpected player/team: {key}")
        result[key] = row
    if not result:
        raise ValueError(f"Empty league table: {path}")
    return result


def season_stats(season, part, totals, advanced):
    if totals.keys() != advanced.keys():
        raise ValueError("NBA totals and advanced players disagree")
    for (pid, code), row in totals.items():
        adv = advanced[pid, code]
        if not row.get("games") or row["games"] != adv.get("games"):
            raise ValueError(f"NBA totals and advanced games disagree for {pid}")
        record = dict(pid=pid, season=season, code=code, part=part,
                      pos=row.get("pos", ""), age=num(row.get("age")))
        record.update({k: num(row.get(k)) for k in STAT_KEYS})
        record.update({k: num(adv.get(k)) for k in ADV_KEYS})
        record["awards"] = row.get("awards", "") if part == "reg" else ""
        yield record


def update_profiles(fetch, changed):
    if not changed:
        return
    players, salaries, transactions = [], [], []
    for pid in sorted(changed):
        fetch(player_path(pid))
        info, pay, _, moves = player_from_cache(pid)
        if info["player"] == pid:
            raise ValueError(f"Missing player profile: {pid}")
        players.append(info)
        salaries.extend(pay)
        transactions.extend(moves)
    for name, new in [("players.csv", players), ("salaries.csv", salaries),
                      ("transactions.csv", transactions)]:
        old = read(name)
        if name == "salaries.csv":
            paid = {(r["pid"], str(r["season"])) for r in new if r["salary"]}
            if any(r["pid"] in changed and r["salary"] and (r["pid"], r["season"]) not in paid
                   for r in old):
                raise ValueError("Lost salary history")
        write(name, [r for r in old if r["pid"] not in changed] + new)


def validate_logs(old, new, season, wins):
    games = {(r["pid"], r["game_id"]) for r in new}
    played = {(r["pid"], r["game_id"]) for r in new if r["did_not_play"] == "False"}
    previous = {(r["pid"], r["game_id"]) for r in old
                if r["season"] == str(season) and r["did_not_play"] == "False"}
    if any(r["season"] != str(season) for r in new):
        raise ValueError("Unexpected NBA season")
    if not new or len(games) != len(new) or not previous.issubset(played):
        raise ValueError("Missing or duplicate NBA player games")
    regular = {r["game_id"] for r in new if r["season_type"] == "REG"}
    # ESPN may include the NBA Cup final, which is outside regular standings.
    if len(regular) - wins not in (0, 1):
        raise ValueError("NBA standings and box scores are out of sync")


def refresh():
    before = {p: p.read_bytes() for p in DATA.glob("*.csv")}
    season = current_season()
    year = bbref_year(season)
    client = Fetcher()

    def fetch(path, optional=False):
        client.refresh_paths.add(path)
        if not client.get(path):
            if optional:
                return False
            raise ValueError(f"Missing required page: {path}")
        return True

    def stats(prefix, part):
        paths = [f"{prefix}_{kind}.html" for kind in ("totals", "advanced")]
        for path in paths:
            fetch(path)
        return list(season_stats(season, part, *map(league_table, paths)))

    old_stats = read("stats.csv")
    prior = [r for r in old_stats if int(r["season"]) == season]
    if dt.date.today().month in (8, 9) and not prior:
        print("Waiting for the new regular season")
        return
    fresh = stats(f"/leagues/NBA_{year}", "reg")
    fetch(f"/leagues/NBA_{year}.html")
    if dt.date.today().month in (4, 5, 6, 7):
        if fetch(f"/playoffs/NBA_{year}.html", optional=True):
            if page(f"/playoffs/NBA_{year}.html").find("table", id="all_playoffs"):
                fresh.extend(stats(f"/playoffs/NBA_{year}", "post"))
    teams = parse_season(season)
    codes = sorted(r["code"] for r in teams)
    wins = sum(r["wins"] for r in teams)
    if len(codes) != 30 or wins != sum(r["losses"] for r in teams):
        raise ValueError("Incomplete NBA standings")
    old_teams = read("team_seasons.csv")
    if wins < sum(int(r["wins"]) for r in old_teams if int(r["season"]) == season):
        raise ValueError("NBA standings regressed")
    key = lambda r: (r["pid"], r["code"], r["part"])
    counts = {key(r): r["games"] for r in fresh}
    if any(counts.get(key(r), 0) < int(r["games"]) for r in prior):
        raise ValueError("Lost player production")
    old_pairs = {(r["pid"], r["code"]) for r in prior}
    changed = {r["pid"] for r in fresh if (r["pid"], r["code"]) not in old_pairs}
    fetch("/contracts/salary-cap-history.html")
    caps = parse_cap()
    if season not in {r["season"] for r in caps}:
        raise ValueError("Missing current salary cap")
    for code in codes:
        fetch(f"/contracts/{code}.html")
    payroll = parse_payrolls(codes)
    old_payroll = read("current_contracts.csv")
    if {r["code"] for r in payroll} != set(codes) or len(payroll) < .9 * len(old_payroll):
        raise ValueError("Incomplete team payrolls")
    def terms(records):
        return {(r["pid"], r["code"], r["future"]) for r in records}
    changed.update(pid for pid, _, _ in terms(payroll) ^ terms(old_payroll))
    update_profiles(fetch, changed)
    write("current_contracts.csv", payroll)
    write("cap_history.csv", caps)
    write("team_seasons.csv", teams + [r for r in old_teams if int(r["season"]) != season])
    write("stats.csv", fresh + [r for r in old_stats if int(r["season"]) != season])
    old_logs = read("game_log.csv")
    subprocess.run([sys.executable, "nba/fetch_game_logs.py"], cwd=ROOT, check=True)
    validate_logs(old_logs, read("game_log.csv"), season, wins)
    if any(before[path] != path.read_bytes() for path in before):
        subprocess.run([sys.executable, "nba/build_dashboard_data.py"], cwd=ROOT, check=True)
    else:
        print("No NBA changes")


if __name__ == "__main__":
    with protect(ROOT / "data", nba=True):
        refresh()
    subprocess.run([sys.executable, "build_site.py"], cwd=ROOT, check=True)
