"""Build the JSON files the NBA page (site/nba.html) reads, from the CSVs in data/nba/.

Run after parse_bbref.py and fetch_game_logs.py. Writes data/dashboard/nba/:

  meta.json          seasons, current cap, "data through" date
  cap_history.json   the cap by season: change from the season before, how much it has grown
                     since (inflation factor), a note on its biggest moves, and the league's
                     highest and median salary that season
  seasons.json       one row per player, season and team: salary that team paid (if any), the
                     player's regular-season and playoff production for that team, his role,
                     deal type and how he arrived. Column-packed to keep the file small.
  contracts.json     contracts pieced together from transactions and salaries: who signed,
                     when, with whom, what kind of deal, seasons covered and what it paid
  players.json       one row per player: bio, draft, career earnings, current team and deal
  team_seasons.json  every team's record, playoff results and payroll on record
  game_log.json      this season, game by game

How seasons are labelled
  role       starter (started at least half his games for the team, and 10+), rotation (15+
             minutes a game), bench (played less), inactive (paid, no games for that team),
             dead (paid by a team that had already waived him: dead money)
  deal       rookie (a first-round pick's four rookie-scale seasons, or a second-round or
             undrafted player's first contract), then by the season's pay from the teams he
             played for: max (22%+ of the cap), minimum (2.4% of the cap or less), veteran
             (everything between), unknown (no pay). Dead money keeps its deal's type.
  arrival    homegrown (drafted here, including draft-night trades), signed (free agent or
             waiver claim), traded (traded for), unknown
"""
from __future__ import annotations

import datetime as dt
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import DASHBOARD, DATA, FIRST_SEASON, FRANCHISES, current_season, label  # noqa: E402

MAX_SHARE, MIN_SHARE = 22.0, 2.4          # % of the cap: max-level and near-minimum pay
REG = ["games", "games_started", "mp", "pts", "trb", "ast", "stl", "blk", "tov", "fg3", "ws", "vorp", "per", "bpm"]
POST = ["games", "games_started", "mp", "pts", "trb", "ast", "stl", "blk", "tov", "fg3", "ws", "vorp"]
SHORT = {"games": "g", "games_started": "gs"}  # JSON names
ARRIVE = {"drafted": "homegrown", "rights_traded": "homegrown", "traded": "traded", "signed": "signed", "ten_day": "signed",
          "two_way": "signed", "claimed": "signed", "converted": "signed", "extension": "signed"}
SIGNINGS = {"signed", "extension", "ten_day", "two_way", "claimed", "converted"}

# What was behind the cap's biggest moves, shown beside the cap timeline. Keep each to league
# history that is on record; leave a season out rather than guess at a cause.
CAP_NOTES = {
    1999: "First full season under the 1999 CBA, which ended the 1998-99 lockout and set maximum salaries for the first time.",
    2005: "First season of the 2005 CBA.",
    2009: "League revenue dipped in the recession, and the cap fell.",
    2011: "The lockout cut the season to 66 games. The new CBA kept the cap where it was.",
    2016: "New national TV deals with ESPN and Turner, about $24 billion over nine years, began. "
          "The players' union turned down the league's plan to phase the jump in.",
    2017: "First season of the 2017 CBA, which added the \"supermax\" extension for stars who stay with their team.",
    2020: "COVID-19 cut league revenue: the season started in late December and the cap stayed flat.",
    2023: "First season of the 2023 CBA, which added a second, stricter tax apron and limits the cap's growth to 10% a season.",
    2025: "New 11-year national media deals with Disney, NBC and Amazon began. The cap rose the 10% the CBA allows.",
}


def clean(v):
    if v is None:
        return None
    if isinstance(v, float):
        if math.isnan(v):
            return None
        return int(v) if v.is_integer() else round(v, 4)
    if hasattr(v, "item"):
        return clean(v.item())
    return v


def write(name: str, rows: list[dict], packed: bool = False, note: str = "") -> None:
    DASHBOARD.mkdir(parents=True, exist_ok=True)
    meta = [{"label": "Built by", "value": "nba/build_dashboard_data.py"}, {"label": "Built", "value": dt.date.today().isoformat()}]
    if note:
        meta.append({"label": "Note", "value": note})
    if packed and rows:
        cols = list(dict.fromkeys(k for r in rows for k in r))
        body = {"columns": cols, "rows": [[clean(r.get(c)) for c in cols] for r in rows], "meta": meta}
    else:
        body = {"rows": [{k: clean(v) for k, v in r.items()} for r in rows], "meta": meta}
    path = DASHBOARD / f"{name}.json"
    path.write_text(json.dumps(body, separators=(",", ":"), ensure_ascii=False))
    print(f"  {name}.json: {len(rows):,} rows, {path.stat().st_size / 1e6:.2f} MB")


def season_end(s: int) -> dt.date:
    return dt.date(s + 1, 6, 30)


# regular season, roughly: late October to mid-April, except the lockout and pandemic seasons
SEASON_DATES = {2011: ((12, 25), (4, 26)), 2019: ((10, 22), (8, 14)), 2020: ((12, 22), (5, 16))}


def season_span(s: int) -> tuple[dt.date, dt.date]:
    a, b = SEASON_DATES.get(s, ((10, 24), (4, 13)))
    return dt.date(s, *a), dt.date(s + 1, *b)


def cap_history(cap: dict, factor: dict, seasons: pd.DataFrame, name: dict, cur: int) -> list[dict]:
    """The cap by season, its change, and what the league paid players that season.

    League pay counts each player once per season (summed across teams), dead money left out;
    league_pay adds dead money back in. Seasons before FIRST_SEASON carry the cap alone.
    """
    live = seasons[(seasons.role != "dead") & (seasons.salary.fillna(0) > 0)].groupby(["season", "pid"]).salary.sum()
    dead = seasons[seasons.role == "dead"].groupby("season").salary.sum()
    out = []
    for s in sorted(cap):
        prev = cap.get(s - 1)
        row = {"season": s, "cap": int(cap[s]), "change": int(cap[s] - prev) if prev else None,
               "change_pct": round(100 * (cap[s] / prev - 1), 2) if prev else None,
               "inflation_factor": round(factor[s], 4), "note": CAP_NOTES.get(s),
               "paid": None, "median": None, "top_pid": None, "top_player": None, "top_salary": None, "max_n": None, "league_pay": None}
        if FIRST_SEASON <= s <= cur and s in live.index.get_level_values(0):
            pay = live.loc[s]
            top = pay.idxmax()
            row.update(paid=int(len(pay)), median=round(float(pay.median())), top_pid=top, top_player=name.get(top),
                       top_salary=round(float(pay.max())), max_n=int((pay >= MAX_SHARE / 100 * cap[s]).sum()),
                       league_pay=round(float(pay.sum() + dead.get(s, 0))))
        out.append(row)
    return out


def main() -> None:
    cur = current_season()
    players = pd.read_csv(DATA / "players.csv", dtype={"nba_id": str})
    sal = pd.read_csv(DATA / "salaries.csv")
    stats = pd.read_csv(DATA / "stats.csv")
    tx = pd.read_csv(DATA / "transactions.csv", dtype=str).fillna("")
    teams = pd.read_csv(DATA / "team_seasons.csv")
    caps = pd.read_csv(DATA / "cap_history.csv")
    current = pd.read_csv(DATA / "current_contracts.csv") if (DATA / "current_contracts.csv").exists() else pd.DataFrame()
    games = pd.read_csv(DATA / "game_log.csv") if (DATA / "game_log.csv").exists() else pd.DataFrame()

    cap = dict(zip(caps.season, caps.cap))
    cap_now = cap.get(cur) or max(cap.values())
    factor = {s: cap_now / c for s, c in cap.items()}
    fr = lambda code: FRANCHISES.get(code, (None, None, None))  # noqa: E731
    name = dict(zip(players.pid, players.player))
    pinfo = players.set_index("pid").to_dict("index")
    champs = {(r.season, r.code): r for r in teams.itertuples()}
    in_progress = not teams[(teams.season == cur) & (teams.champion == True)].shape[0]  # noqa: E712
    last_complete = cur - 1 if in_progress else cur

    # ---- transactions per player, in order ----
    tx["d"] = pd.to_datetime(tx["date"], errors="coerce").dt.date
    tx = tx[tx.d.notna()].sort_values(["pid", "d"], kind="stable")
    txs = {pid: g.to_dict("records") for pid, g in tx.groupby("pid")}

    def fran(code):
        return fr(code)[0]

    # draft date, and the end of that summer: moves before it (a pick traded before the draft, a
    # draft-night trade, signing the rookie deal) all count as being drafted by the team he starts with
    drafted_on = {pid: next((t["d"] for t in ts if t["kind"] == "drafted"), None) for pid, ts in txs.items()}

    def draft_summer(pid, d):
        dd = drafted_on.get(pid)
        return dd is not None and d <= dt.date(dd.year, 10, 1)

    # stint starts: moves onto a team he wasn't already on (re-signing or extending is not an arrival)
    def stints(pid):
        out, on = [], None
        for t in txs.get(pid, []):
            k, to = t["kind"], t["to_code"]
            if drafted_on.get(pid) and t["d"] < drafted_on[pid]:
                continue  # his draft pick changing hands before he was picked
            if k in ("waived", "released", "retired"):
                on = None
            elif k == "extension":
                on = fran(to) or on
            elif k in ARRIVE and to and fran(to) != on:
                out.append(t)
                on = fran(to)
        return out

    def arrival(pid, franchise, season):
        best = None
        for t in stint_cache.get(pid, []):
            if fran(t["to_code"]) == franchise and t["d"] <= season_end(season):
                best = t
        if best is None:
            return "unknown"
        if draft_summer(pid, best["d"]):
            return "homegrown"
        if best["kind"] == "rights_traded" or (best["kind"] == "traded" and "draft" in best["text"].lower() and "rights" in best["text"].lower()):
            return "homegrown"
        return ARRIVE.get(best["kind"], "unknown")

    stint_cache = {pid: stints(pid) for pid in txs}

    def waived_by(pid, franchise, season):
        """Waived or released by this franchise before this season's regular season ended
        (a waiver in May or June clears next season's salary, not this one's)."""
        for t in txs.get(pid, []):
            if t["kind"] in ("waived", "released") and fran(t["from_code"]) == franchise and t["d"] <= dt.date(season + 1, 4, 20):
                last = t
                # a later return to the team means he wasn't dead money there any more
                back = [u for u in stint_cache.get(pid, []) if fran(u["to_code"]) == franchise and u["d"] > t["d"] and u["d"] <= season_end(season)]
                if not back:
                    return last
        return None

    def traded_away(pid, franchise, season):
        return any(t["kind"] == "traded" and fran(t["from_code"]) == franchise and dt.date(season, 7, 1) <= t["d"] <= season_end(season)
                   for t in txs.get(pid, []))

    # ---- rookie windows ----
    def rookie_seasons(pid, paid_seasons):
        """Seasons on his first NBA contract, counted from his debut (or first paid) season."""
        info = pinfo.get(pid, {})
        if not paid_seasons:
            return set()
        first = min(paid_seasons)
        debut = pd.to_datetime(info.get("debut"), errors="coerce")
        if pd.notna(debut):
            first = min(first, debut.year if debut.month >= 7 else debut.year - 1)
        rnd = info.get("draft_round")
        if rnd == 1 or rnd == 1.0:
            end = first + 3
            for t in txs.get(pid, []):
                s = t["d"].year if t["d"].month >= 7 else t["d"].year - 1
                if t["kind"] in ("waived", "released") and first <= s <= end:
                    end = min(end, s if t["d"].month < 7 else s - 1)  # waived: the rookie deal ends
            return set(range(first, end + 1))
        # second round / undrafted: first contract, until the next signing takes effect (at most four seasons)
        sign = [t for t in txs.get(pid, []) if t["kind"] in SIGNINGS and t["kind"] not in ("ten_day",)]
        eff = sorted({(t["d"].year if t["d"].month >= 7 else t["d"].year - 1) + (1 if t["kind"] == "extension" else 0) for t in sign})
        later = [s for s in eff if s > first]
        end = min(first + 3, (later[0] - 1) if later else first + 1)
        return set(range(first, end + 1))

    # ---- this season's pay: salary histories stop at last season, so take it from the payroll pages ----
    if len(current):
        have = set(zip(sal.pid, sal.season))
        add = []
        for r in current.itertuples():
            for part in (r.future if isinstance(r.future, str) else "").split(";"):
                bits = part.split(":")
                if len(bits) == 3 and int(bits[0]) == cur and (r.pid, cur) not in have:
                    add.append({"pid": r.pid, "season": cur, "team_name": FRANCHISES.get(r.code, ("", "", ""))[2], "code": r.code, "salary": float(bits[1])})
        if add:
            sal = pd.concat([sal, pd.DataFrame(add)], ignore_index=True)
            print(f"Added {len(add):,} {label(cur)} salaries from team payroll pages")

    # ---- build season rows ----
    sal_all = sal
    sal = sal[sal.season >= FIRST_SEASON].copy()
    sal["franchise"] = sal["code"].map(fran)
    stats = stats[stats.season >= FIRST_SEASON]
    reg = stats[stats.part == "reg"].set_index(["pid", "season", "code"])
    post = stats[stats.part == "post"].set_index(["pid", "season", "code"])
    keys = set(zip(sal.pid, sal.season, sal.code)) | set(reg.index) | set(post.index)
    paid = sal.groupby(["pid", "season"]).salary.sum().to_dict()
    pay = sal.groupby(["pid", "season", "code"]).salary.sum().to_dict()
    played = defaultdict(set)
    for (pid, s, code) in reg.index:
        played[(pid, s)].add(code)

    # a salary row for a team he never played for, after a trade away: the pay follows him to his new team
    moved = {}
    for (pid, s, code), v in list(pay.items()):
        if code in played[(pid, s)] or not played[(pid, s)]:
            continue
        if traded_away(pid, fran(code), s) and not waived_by(pid, fran(code), s):
            to = max(played[(pid, s)], key=lambda c: reg.loc[(pid, s, c), "games"] if (pid, s, c) in reg.index else 0)
            pay[(pid, s, to)] = pay.get((pid, s, to), 0) + v
            moved[(pid, s, code)] = to
            del pay[(pid, s, code)]
    # a mid-season trade: Basketball-Reference lists the season's salary under the team the season's
    # last trade sent him to. Split it across the teams of that trade chain by days of the regular
    # season with each (salary is paid out over the season); days with a team he never played for
    # roll forward to the next team. Skipped when an earlier team already has its own share listed,
    # or when the last team had already waived him that year (its row then mixes in that old deal).
    def signed_after(pid, s, franchise, d):
        return any(t["kind"] in SIGNINGS and fran(t["to_code"]) == franchise and d < t["d"] <= season_end(s) for t in txs.get(pid, []))

    split = 0
    for (pid, s, x), amount in list(pay.items()):
        trades = sorted((t for t in txs.get(pid, []) if t["kind"] == "traded" and dt.date(s, 7, 1) <= t["d"] <= season_end(s)),
                        key=lambda t: t["d"])
        if not amount or not trades or fran(trades[-1]["to_code"]) != fran(x):
            continue
        # waived by this team earlier (a buyout he was traded back into): its row holds that old money too
        if any(t["kind"] in ("waived", "released") and fran(t["from_code"]) == fran(x) and dt.date(s, 6, 1) <= t["d"] < trades[-1]["d"]
               for t in txs.get(pid, [])):
            continue
        start, end = season_span(s)
        chain, days, on, since = [], defaultdict(int), fran(trades[0]["from_code"]), start
        for t in trades:
            d = min(max(t["d"], start), end)
            days[on] += (d - since).days
            chain.append(on)
            on, since = fran(t["to_code"]), d
        days[on] += (end - since).days
        chain.append(on)
        here = {fran(c): c for c in played[(pid, s)]}  # franchise -> the code he played under
        earlier = [f for f in dict.fromkeys(chain) if f != fran(x)]
        if any(f in here and (pid, s, here[f]) in pay and not signed_after(pid, s, f, trades[-1]["d"]) for f in earlier):
            continue
        weight, carry = {}, 0
        for f in dict.fromkeys(chain):
            if f == fran(x) or f in here:
                weight[f] = days[f] + carry
                carry = 0
            else:
                carry += days[f]
        weight[fran(x)] += carry
        total = sum(weight.values())
        if len(weight) < 2 or total <= 0:
            continue
        for f, w in weight.items():
            share = round(amount * w / total)
            if f == fran(x):
                pay[(pid, s, x)] = share
            else:
                pay[(pid, s, here[f])] = pay.get((pid, s, here[f]), 0) + share
        split += 1
    print(f"Split {split:,} season salaries across teams after mid-season trades")
    keys = (keys - set(moved)) | set(pay)

    rookie = {pid: rookie_seasons(pid, sorted(g.season.unique())) for pid, g in sal_all.groupby("pid")}

    rows = []
    for (pid, s, code) in sorted(keys):
        if pid not in name:
            continue
        r = reg.loc[(pid, s, code)] if (pid, s, code) in reg.index else None
        p = post.loc[(pid, s, code)] if (pid, s, code) in post.index else None
        if isinstance(r, pd.DataFrame):
            r = r.iloc[0]
        if isinstance(p, pd.DataFrame):
            p = p.iloc[0]
        f = fr(code)
        salary = pay.get((pid, s, code))
        total = paid.get((pid, s))
        g = (r["games"] if r is not None else 0) or 0
        if g > 0:
            gs, mp = (r["games_started"] or 0), (r["mp"] or 0)
            role = "starter" if gs >= max(10, 0.5 * g) else "rotation" if mp / g >= 15 else "bench"
        elif salary:
            role = "dead" if waived_by(pid, f[0], s) else "inactive"
        else:
            role = "bench"
        t = champs.get((s, code))
        po_g = (p["games"] or 0) if p is not None else 0
        row = {"pid": pid, "season": s, "code": code, "team": f[1], "franchise": f[0],
               "salary": salary, "cap_pct": round(100 * salary / cap[s], 3) if salary and s in cap else None,
               "f": round(factor.get(s, 1), 4), "paid": 1 if total else 0, "cls": None, "role": role,
               "arrival": arrival(pid, f[0], s)}
        for k in REG:
            row[SHORT.get(k, k)] = clean(r[k]) if r is not None else None
        for k in POST:
            row["po_" + SHORT.get(k, k)] = clean(p[k]) if p is not None else None
        row["awards"] = (r["awards"] if r is not None and isinstance(r["awards"], str) else None)
        row["finals"] = 1 if t is not None and t.finals and po_g > 0 else None
        row["title"] = 1 if t is not None and t.champion and po_g > 0 else None
        if role == "dead":
            w = waived_by(pid, f[0], s)
            row["waived"] = w["date"] if w else None
        rows.append(row)

    # deal type, settled once every row has its role: a season's pay from the teams he played for
    # (an old team's dead money doesn't make a new deal look bigger), and dead money takes the type
    # of the deal it came from (his last season playing for that team, or the deal he arrived with)
    def deal(pid, s, amount):
        if not amount:
            return "unknown"
        if s in rookie.get(pid, set()):
            return "rookie"
        share = 100 * amount / cap[s] if s in cap else None
        return "veteran" if share is None else "max" if share >= MAX_SHARE else "minimum" if share <= MIN_SHARE else "veteran"

    live = defaultdict(float)
    for row in rows:
        if row["role"] != "dead" and row["salary"]:
            live[(row["pid"], row["season"])] += row["salary"]
    last_here, last_any = {}, {}
    for row in sorted(rows, key=lambda r: (r["pid"], r["season"], r["role"] == "dead")):
        pid, s = row["pid"], row["season"]
        if row["role"] == "dead":
            row["cls"] = last_here.get((pid, row["franchise"])) or last_any.get(pid) or deal(pid, s, paid.get((pid, s)))
        else:
            row["cls"] = deal(pid, s, live.get((pid, s)) or paid.get((pid, s)))
            if row["salary"]:
                last_here[(pid, row["franchise"])] = last_any[pid] = row["cls"]
    seasons = pd.DataFrame(rows)

    # ---- players ----
    cur_rows = seasons[seasons.season == cur]
    now_team = {}
    for pid, g in cur_rows[cur_rows.g.fillna(0) > 0].groupby("pid"):
        last = games[(games.pid == pid) & (~games.did_not_play)].sort_values("date").tail(1) if len(games) else pd.DataFrame()
        now_team[pid] = fr(last.team.iloc[0])[1] if len(last) else g.sort_values("g").team.iloc[-1]
    deal_now = {}
    for r in current.itertuples() if len(current) else []:
        m = re.search(r"Signed (?:an? )?(\d+)-yr/\$([\d.]+)M ([a-z ]*?)(?:contract )?(?:extension)?\s*([A-Z][a-z]+ \d+, \d{4})?", r.notes or "")
        deal_now[r.pid] = (f"{m.group(1)}-yr/${m.group(2)}M" + (" extension" if "extension" in m.group(0) else "")
                           + (f", signed {m.group(4)}" if m.group(4) else "")) if m else None
        now_team.setdefault(r.pid, r.franchise)
    by_pid = seasons.groupby("pid")
    prow = []
    for r in players.itertuples():
        if r.pid not in by_pid.groups:
            continue
        g = by_pid.get_group(r.pid)
        prow.append({"pid": r.pid, "player": r.player, "entry": r.entry, "college": r.college if isinstance(r.college, str) else None,
                     "pos": r.pos_group if isinstance(r.pos_group, str) else None, "position": r.position if isinstance(r.position, str) else None,
                     "draft_year": r.draft_year, "draft_round": r.draft_round, "draft_pick": r.draft_pick,
                     "career_earnings": r.career_salary, "all_star": r.all_star, "titles": int(g.title.fillna(0).sum()),
                     "first": int(g.season.min()), "last": int(g.season.max()), "has_pay": bool(g.paid.max()),
                     "current_team": now_team.get(r.pid), "current_contract": deal_now.get(r.pid)})

    # ---- contracts, from transactions and salaries ----
    contracts = []
    sal_by = sal.groupby("pid")
    for pid, g in sal_by:
        if pid not in name:
            continue
        g = g.assign(franchise=g["code"].map(fran))
        by_season = g.groupby("season").salary.sum().to_dict()
        evs = []
        info = pinfo.get(pid, {})
        rk = sorted(rookie.get(pid, set()))
        for t in txs.get(pid, []):
            k = t["kind"]
            if k not in ("drafted", "signed", "extension", "two_way", "ten_day", "converted"):
                continue
            s = t["d"].year if t["d"].month >= 7 else t["d"].year - 1
            eff = s + (1 if k == "extension" else 0)
            if rk and k in ("signed", "extension") and rk[0] <= eff <= rk[-1] and info.get("draft_round") == 1 and fran(t["to_code"]) == fran(info.get("draft_code")):
                eff = rk[-1] + 1  # an extension signed during the rookie scale starts after it
            if k == "drafted":
                eff = rk[0] if rk else s
            evs.append({**t, "eff": eff})
        evs.sort(key=lambda e: (e["eff"], e["d"]))
        # one contract per effective season (a 10-day followed by a rest-of-season deal: keep the last),
        # except that signing the rookie deal, maybe after a draft-night trade, is the draft's contract
        dedup = {}
        for e in evs:
            prev = dedup.get(e["eff"])
            if prev is not None and prev["kind"] == "drafted" and e["kind"] == "signed" and draft_summer(pid, e["d"]):
                dedup[e["eff"]] = {**prev, "to_code": e["to_code"]}
                continue
            dedup[e["eff"]] = e
        evs = sorted(dedup.values(), key=lambda e: e["eff"])
        # seasons after a rookie scale with no recorded next deal: a placeholder, not a stretched rookie deal
        filled = []
        for i, e in enumerate(evs):
            filled.append(e)
            nxt = evs[i + 1]["eff"] if i + 1 < len(evs) else max(by_season) + 1
            if e["kind"] == "drafted" and rk and nxt > rk[-1] + 1:
                filled.append({**e, "kind": "unrecorded", "eff": rk[-1] + 1, "date": ""})
        evs = filled
        on_team = None
        for i, e in enumerate(evs):
            start = e["eff"]
            end = (evs[i + 1]["eff"] - 1) if i + 1 < len(evs) else max(by_season) if by_season else start
            yrs = [s for s in range(start, end + 1) if s in by_season and s >= FIRST_SEASON]
            if not yrs or e["kind"] in ("ten_day",):
                continue
            earned = sum(by_season[s] for s in yrs)
            k = e["kind"]
            # a sign-and-trade (traded by the signing team within days): the deal belongs to the team he went to
            sat = next((t for t in txs.get(pid, []) if t["kind"] == "traded" and k in ("signed", "extension") and t["from_code"]
                        and fran(t["from_code"]) == fran(e["to_code"]) and dt.timedelta(0) <= t["d"] - e["d"] <= dt.timedelta(days=3)), None)
            if sat is not None:
                e = {**e, "to_code": sat["to_code"]}
            if k == "drafted":  # the team that paid his first season (after any draft-night trade)
                first_team = g[g.season == start].sort_values("salary", ascending=False).code.tolist()
                if first_team:
                    e = {**e, "to_code": first_team[0]}
            team_f = fran(e["to_code"]) if k != "unrecorded" else (g[g.season == start].franchise.dropna().tolist() or [None])[0]
            prev_f = on_team
            if k == "unrecorded":
                ctype = "Not on record"
            elif k == "drafted":
                ctype = "Rookie scale" if info.get("draft_round") == 1 else "Drafted (2nd round)"
            elif k == "extension":
                ctype = "Extension"
            elif k == "two_way":
                ctype = "Two-way"
            elif k == "converted":
                ctype = "Converted two-way"
            else:
                ctype = "Re-signed" if prev_f == team_f else "Free agent"
            on_team = team_f
            exits = [t for t in txs.get(pid, []) if t["kind"] in ("traded", "waived", "released") and dt.date(start, 7, 1) <= t["d"] <= season_end(end)]
            status = "Current" if end >= cur and cur in by_season else ("Waived" if any(x["kind"] in ("waived", "released") for x in exits)
                                                                    else "Traded" if exits else "Expired")
            apy = earned / len(yrs)
            pct = sum(100 * by_season[s] / cap[s] for s in yrs if s in cap) / len(yrs)
            team_nick = FRANCHISES.get(e["to_code"], (None, None))[1] if k != "unrecorded" else \
                (g[g.season == start].code.map(lambda c: fr(c)[1]).dropna().tolist() or [team_f])[0]
            contracts.append({"contract_id": f"{pid}-{start}-{k}", "pid": pid, "player": name[pid],
                              "team": team_nick or team_f, "franchise": team_f,
                              "signed": e["date"], "year_signed": start, "contract_type": ctype,
                              "contract_class": "rookie" if (k == "drafted" or (rk and start in rk)) else "veteran",
                              "status": status, "seasons": len(yrs), "first": yrs[0], "last": yrs[-1],
                              "amount_earned": round(earned), "apy": round(apy), "apy_pct_of_cap": round(pct, 2),
                              "inflated_apy": round(sum(by_season[s] * factor.get(s, 1) for s in yrs) / len(yrs)),
                              "inflated_total": round(sum(by_season[s] * factor.get(s, 1) for s in yrs)),
                              "inflation_factor": round(factor.get(start, 1), 4)})
    # current deals: add the terms from team payroll notes
    terms = {}
    for r in current.itertuples() if len(current) else []:
        fut = [x.split(":") for x in (r.future if isinstance(r.future, str) else "").split(";") if x.count(":") == 2]
        terms[r.pid] = {"future": sum(float(v) for _, v, _ in fut), "future_seasons": len(fut),
                        "options": ", ".join(f"{label(int(s))} {o}" for s, _, o in fut if o), "guaranteed": r.guaranteed, "terms": deal_now.get(r.pid)}
    for c in contracts:
        if c["status"] == "Current" and c["pid"] in terms:
            c.update({k: v for k, v in terms[c["pid"]].items() if v not in (None, "")})

    # ---- team seasons ----
    payroll = sal.groupby(["season", "franchise"]).salary.sum().to_dict()
    trows = []
    for t in teams.itertuples():
        if t.season < FIRST_SEASON or t.wins != t.wins:
            continue
        trows.append({"franchise": t.franchise, "season": t.season, "code": t.code, "team": t.team, "wins": t.wins, "losses": t.losses,
                      "po_wins": t.po_wins, "po_losses": t.po_losses, "po_series_won": t.po_series_won,
                      "finals": bool(t.finals), "champion": bool(t.champion), "payroll": payroll.get((t.season, t.franchise))})

    # ---- game log ----
    glog = []
    if len(games):
        g2 = games[games.pid.isin(name.keys())].copy()
        g2["team"] = g2["team"].map(lambda c: fr(c)[1])
        g2["opponent"] = g2["opponent"].map(lambda c: fr(c)[1])
        keep = ["pid", "season", "date", "season_type", "team", "opponent", "home", "started", "did_not_play", "outcome",
                "points_for", "points_against", "minutes", "pts", "reb", "ast", "stl", "blk", "tov", "fg3m", "fg3a", "fgm", "fga", "plus_minus"]
        glog = g2[keep].to_dict("records")

    through = games.loc[~games.did_not_play, "date"].max() if len(games) else None
    meta = {"sport": "nba", "current_season": cur, "last_complete_season": last_complete, "first_season": FIRST_SEASON,
            "first_stats_season": FIRST_SEASON, "cap_current": cap_now, "through_season": cur, "through_date": through,
            "through_games": int(games.loc[~games.did_not_play].drop_duplicates(["date", "team"]).shape[0] / 2) if len(games) else None,
            "refreshed": dt.date.today().isoformat(), "max_share": MAX_SHARE, "min_share": MIN_SHARE}

    print(f"Season rows: {len(seasons):,} ({seasons.paid.sum():,} in paid seasons); roles {seasons.role.value_counts().to_dict()}")
    print(f"Deal types: {seasons[seasons.paid == 1].cls.value_counts().to_dict()}; arrivals {seasons.arrival.value_counts().to_dict()}")
    write("meta", [meta])
    write("cap_history", cap_history(cap, factor, seasons, name, cur), note="Cap from Basketball-Reference's salary cap history; notes from CAP_NOTES in this script.")
    write("seasons", seasons.to_dict("records"), packed=True)
    write("contracts", contracts, packed=True)
    write("players", prow, packed=True)
    write("team_seasons", trows)
    write("game_log", glog, packed=True)


if __name__ == "__main__":
    main()
