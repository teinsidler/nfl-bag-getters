"""Parse the cached Basketball-Reference pages (from fetch_bbref.py) into CSVs in data/nba/.

Reads only the cache: no network. Seasons are keyed by the year they start (2026 = 2026-27).

Writes:
  players.csv         one row per player: name, NBA Stats id, position, draft, college, debut,
                      career salary on record, All-Star selections, parsed-page flag
  salaries.csv        salary by season and paying team, as Basketball-Reference lists it
  stats.csv           regular-season and playoff totals plus advanced stats, one row per
                      player, season, team and part (reg / post); multi-team totals rows dropped
  transactions.csv    drafted, signed, extended, traded, waived, claimed, released, with teams
  team_seasons.csv    every team's record, playoff wins and losses, Finals and titles
  cap_history.csv     the salary cap by season
  current_contracts.csv  each current team's payroll page: salary by future season, options,
                      guaranteed money and the contract notes ("Signed 3-yr/$146M ...")

Stops without writing anything if pages are missing from the cache, since it would replace
complete CSVs with partial ones; --allow-partial writes what there is.

    python nba/parse_bbref.py
    python nba/parse_bbref.py --allow-partial
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from bs4 import BeautifulSoup, SoupStrainer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import (CACHE, DATA, FIRST_SEASON, FRANCHISES, MULTI_TEAM, bbref_year, code_for_name,  # noqa: E402
                    current_season, season_from_label)
from fetch_bbref import Fetcher, player_path, players_in_totals, season_paths, teams_in_totals  # noqa: E402

COMMENT = re.compile(r"<!--|-->")
NBA_ID = re.compile(r"stats\.nba\.com/player/(\d+)")


# the parts of a player page that parse_player reads (building only these is several times faster)
PLAYER_PARTS = SoupStrainer(id={"meta", "all_salaries", "div_transactions", "totals_stats", "totals_stats_post",
                                "advanced", "advanced_post"})


def page(path: str, only: SoupStrainer | None = None) -> BeautifulSoup | None:
    p = CACHE / (path.strip("/") + ".gz")
    if not p.exists():
        return None
    html = gzip.decompress(p.read_bytes()).decode("utf-8")
    # Basketball-Reference ships most tables inside HTML comments and reveals them with script
    soup = BeautifulSoup(COMMENT.sub("", html), "lxml", parse_only=only)
    soup.raw_html = html  # for regex lookups, which are much faster than re-serializing the soup
    return soup


def num(text):
    t = (text or "").replace("$", "").replace(",", "").replace("%", "").strip()
    if t in ("", "-"):
        return None
    try:
        v = float(t)
    except ValueError:
        return None
    return int(v) if v.is_integer() else v


def rows(table, keep_partial: bool = True):
    """tbody rows of a stats table as {data-stat: text}, plus a few attributes."""
    if table is None:
        return []
    body = table.find("tbody") or table  # some tables have bare rows, no thead/tbody
    out = []
    for tr in body.find_all("tr", recursive=False):
        cls = tr.get("class") or []
        if "thead" in cls or "spacer" in cls:
            continue
        r = {"_partial": "partial_table" in cls}
        for c in tr.find_all(["th", "td"], recursive=False):
            k = c.get("data-stat")
            if not k:
                continue
            r[k] = c.get_text(" ", strip=True)
            if c.get("data-append-csv"):
                r["_id"] = c["data-append-csv"]
            if c.get("csk"):
                r["_csk_" + k] = c["csk"]
            a = c.find("a")
            if a is not None and a.get("href"):
                r["_href_" + k] = a["href"]
        out.append(r)
    return out


def team_from_href(href: str | None) -> str | None:
    m = re.search(r"/teams/([A-Z0-9]{3})/", href or "")
    return m.group(1) if m else None


def parse_date(text: str) -> dt.date | None:
    try:
        return dt.datetime.strptime(" ".join(text.replace(",", " , ").split()).replace(" ,", ","), "%B %d, %Y").date()
    except ValueError:
        return None


def season_of(d: dt.date) -> int:
    """The season a date falls in: the NBA year turns over on July 1."""
    return d.year if d.month >= 7 else d.year - 1


# ---------- transactions ----------
KINDS = [
    (re.compile(r"^Drafted by", re.I), "drafted"),
    (re.compile(r"^(As part of a .*trade, )?traded by", re.I), "traded"),
    (re.compile(r"^Draft rights traded", re.I), "rights_traded"),
    (re.compile(r"^Waived by", re.I), "waived"),
    (re.compile(r"^Released by", re.I), "released"),
    (re.compile(r"^Claimed on waivers by", re.I), "claimed"),
    (re.compile(r"^Signed a (contract )?extension|^Signed an extension", re.I), "extension"),
    (re.compile(r"^Signed a (second )?10-day contract", re.I), "ten_day"),
    (re.compile(r"two-way", re.I), "two_way"),
    (re.compile(r"^(Signed|Re-signed)", re.I), "signed"),
    (re.compile(r"^Converted", re.I), "converted"),
    (re.compile(r"retire", re.I), "retired"),
    (re.compile(r"^(Assigned to|Recalled from)", re.I), "gleague"),
    (re.compile(r"^Suspended", re.I), "suspended"),
]


def classify(text: str) -> str:
    for pat, kind in KINDS:
        if pat.search(text):
            return kind
    return "other"


def parse_transactions(soup, pid):
    box = soup.find(id="div_transactions")
    out = []
    if box is None:
        return out
    for p in box.find_all("p", class_="transaction"):
        strong = p.find("strong")
        d = parse_date(strong.get_text(" ", strip=True)) if strong else None
        text = p.get_text(" ", strip=True)
        text = re.sub(r"^[^:]*:\s*", "", text, count=1) if strong else text
        text = re.sub(r"\s+([.,;)])", r"\1", " ".join(text.split()))
        kind = classify(text)
        # the player's own move is the first from/to pair (later pairs in a multi-team trade are other players)
        frm = next((a["data-attr-from"] for a in p.find_all("a") if a.get("data-attr-from")), None)
        to = next((a["data-attr-to"] for a in p.find_all("a") if a.get("data-attr-to")), None)
        if kind in ("signed", "extension", "ten_day", "two_way", "claimed", "drafted", "converted") and to is None:
            to = next((team_from_href(a.get("href")) for a in p.find_all("a") if team_from_href(a.get("href"))), None)
        if kind in ("waived", "released") and frm is None:
            frm = next((team_from_href(a.get("href")) for a in p.find_all("a") if team_from_href(a.get("href"))), None)
        out.append({"pid": pid, "date": d.isoformat() if d else "", "season": season_of(d) if d else "",
                    "kind": kind, "from_code": frm or "", "to_code": to or "", "text": text[:400]})
    return out


# ---------- player pages ----------
POS = {"Point Guard": "G", "Shooting Guard": "G", "Guard": "G", "Small Forward": "F", "Power Forward": "F",
       "Forward": "F", "Center": "C"}
STAT_KEYS = ["games", "games_started", "mp", "pts", "trb", "ast", "stl", "blk", "tov", "fg3", "fga", "fta", "fg", "ft"]
ADV_KEYS = ["per", "ts_pct", "usg_pct", "ows", "dws", "ws", "ws_per_48", "bpm", "vorp"]


def parse_player(pid: str, soup):
    meta = soup.find(id="meta")
    name = None
    if meta is not None:
        h1 = meta.find("h1")
        name = h1.get_text(" ", strip=True) if h1 else None
    info = {"pid": pid, "player": name or pid, "nba_id": "", "position": "", "pos_group": "", "born": "",
            "college": "", "draft_year": "", "draft_round": "", "draft_pick": "", "draft_code": "", "entry": "",
            "debut": "", "career_salary": "", "all_star": 0}
    m = NBA_ID.search(soup.raw_html)
    if m:
        info["nba_id"] = m.group(1)
    for p in (meta.find_all("p") if meta is not None else []):
        t = " ".join(p.get_text(" ", strip=True).split())
        if t.startswith("Position:"):
            pos = re.sub(r"^Position:\s*", "", t).split("▪")[0].strip()
            info["position"] = pos
            first = re.split(r",| and ", pos)[0].strip()
            info["pos_group"] = POS.get(first, "")
        elif t.startswith("Born:"):
            bd = re.search(r"Born:\s*([A-Za-z]+ \d+ , \d{4})", t)
            d = parse_date(bd.group(1)) if bd else None
            info["born"] = d.isoformat() if d else ""
        elif t.startswith("College:"):
            info["college"] = re.sub(r"^College:\s*", "", t).split("▪")[0].strip()
        elif t.startswith("Draft:"):
            dm = re.search(r"(\d)(?:st|nd|rd|th) round \((\d+)(?:st|nd|rd|th) pick, (\d+)(?:st|nd|rd|th) overall\), (\d{4}) NBA Draft", t)
            team_a = p.find("a", href=re.compile(r"/teams/[A-Z0-9]{3}/draft"))
            if dm:
                info.update(draft_round=int(dm.group(1)), draft_pick=int(dm.group(3)), draft_year=int(dm.group(4)),
                            draft_code=team_from_href(team_a["href"]) if team_a else "")
                nick = FRANCHISES.get(info["draft_code"], ("", "", ""))[1]
                info["entry"] = f"{dm.group(4)} Draft, Round {dm.group(1)}, #{dm.group(3)} overall" + (f" ({nick})" if nick else "")
        elif t.startswith("NBA Debut:"):
            d = parse_date(re.sub(r"^NBA Debut:\s*", "", t))
            info["debut"] = d.isoformat() if d else ""
    if not info["entry"]:
        info["entry"] = "Undrafted"

    salaries = []
    for r in rows(soup.find("table", id="all_salaries")):
        s = season_from_label(r.get("season"))
        if s is None:
            continue
        code = code_for_name(r.get("team_name", ""), s)
        salaries.append({"pid": pid, "season": s, "team_name": r.get("team_name", ""), "code": code or "",
                         "salary": num(r.get("_csk_salary") or r.get("salary"))})
    info["career_salary"] = sum(x["salary"] or 0 for x in salaries) or ""

    stats = []
    for part, tot_id, adv_id in (("reg", "totals_stats", "advanced"), ("post", "totals_stats_post", "advanced_post")):
        adv = {}
        for r in rows(soup.find("table", id=adv_id)):
            s = season_from_label(r.get("year_id"))
            if s is not None and r.get("comp_name_abbr", "NBA") == "NBA":
                adv[(s, r.get("team_name_abbr"))] = r
        for r in rows(soup.find("table", id=tot_id)):
            s = season_from_label(r.get("year_id"))
            code = r.get("team_name_abbr")
            if s is None or r.get("comp_name_abbr", "NBA") != "NBA" or not code:
                continue
            awards = [a for a in re.split(r"\s*,\s*", r.get("awards") or "") if a]
            if part == "reg" and "AS" in awards:
                info["all_star"] += 1
            if code in MULTI_TEAM or not re.fullmatch(r"[A-Z0-9]{3}", code):
                continue  # multi-team totals (per-team rows follow), or "Did not play - injured" notes
            a = adv.get((s, code), {})
            row = {"pid": pid, "season": s, "code": code, "part": part, "pos": r.get("pos", ""), "age": num(r.get("age"))}
            row.update({k: num(r.get(k)) for k in STAT_KEYS})
            row.update({k: num(a.get(k)) for k in ADV_KEYS})
            row["awards"] = ",".join(awards) if part == "reg" else ""
            stats.append(row)
    # a few salary rows have an empty team cell (Ray McCallum's 2013-14): use the one team he played for that season
    for x in salaries:
        if not x["code"]:
            played = {r["code"] for r in stats if r["season"] == x["season"] and r["part"] == "reg"}
            if len(played) == 1:
                x["code"] = played.pop()
    return info, salaries, stats, parse_transactions(soup, pid)


# ---------- season pages ----------
SERIES = re.compile(r"^(?P<round>.+?) (?P<w>[A-Z][\w.' /-]+?) over (?P<l>[A-Z][\w.' /-]+?) \((?P<gw>\d)-(?P<gl>\d)\)")


def parse_season(season: int):
    y = bbref_year(season)
    teams = {}
    st = page(f"/leagues/NBA_{y}.html")
    if st is not None:
        for tid in ("confs_standings_E", "confs_standings_W", "divs_standings_E", "divs_standings_W"):
            for r in rows(st.find("table", id=tid)):
                code = team_from_href(r.get("_href_team_name"))
                if code and r.get("wins") not in (None, ""):
                    teams[code] = {"season": season, "code": code, "wins": num(r["wins"]), "losses": num(r["losses"]),
                                   "po_wins": 0, "po_losses": 0, "po_series": 0, "po_series_won": 0, "finals": False, "champion": False}
    po = page(f"/playoffs/NBA_{y}.html")
    if po is not None:
        table = po.find("table", id="all_playoffs")
        for tr in (table.find_all("tr") if table is not None else []):
            cls = tr.get("class") or []
            if "toggleable" in cls:
                continue
            if not tr.find_all("td"):
                continue
            links = [team_from_href(a.get("href")) for a in tr.find_all("a") if team_from_href(a.get("href"))]
            m = SERIES.match(" ".join(tr.get_text(" ", strip=True).split()))
            if not m or len(links) < 2:
                continue
            w, l = links[0], links[1]
            gw, gl = int(m.group("gw")), int(m.group("gl"))
            for code, won, lost, series_won in ((w, gw, gl, 1), (l, gl, gw, 0)):
                t = teams.setdefault(code, {"season": season, "code": code, "wins": None, "losses": None, "po_wins": 0, "po_losses": 0,
                                            "po_series": 0, "po_series_won": 0, "finals": False, "champion": False})
                t["po_wins"] += won; t["po_losses"] += lost; t["po_series"] += 1; t["po_series_won"] += series_won
                if m.group("round").strip() == "Finals":
                    t["finals"] = True
                    t["champion"] = t["champion"] or bool(series_won)
    for t in teams.values():
        f = FRANCHISES.get(t["code"], ("", "", ""))
        t["franchise"], t["team"] = f[0], f[1]
    return list(teams.values())


def parse_cap():
    s = page("/contracts/salary-cap-history.html")
    out = []
    for r in rows(s.find("table", id="salary_cap_history") if s else None):
        season = season_from_label(r.get("year_id"))
        cap = num(r.get("_csk_cap") or r.get("cap"))
        if season is not None and cap:
            out.append({"season": season, "cap": cap})
    return out


def parse_payrolls(codes):
    out = []
    for code in codes:
        s = page(f"/contracts/{code}.html")
        if s is None:
            continue
        t = s.find("table", id="contracts")
        if t is None:
            continue
        heads = [th.get_text(" ", strip=True) for th in t.find("thead").find_all("tr")[-1].find_all("th")]
        seasons = [season_from_label(h) for h in heads]
        notes = {}
        nt = s.find("table", id="payroll-notes")
        for tr in (nt.find_all("tr") if nt is not None else []):
            a = tr.find("a", href=re.compile(r"/players/"))
            cell = tr.find("td", {"data-stat": "notes"})
            if a and cell is not None:
                items = [" ".join(li.get_text(" ", strip=True).split()) for li in cell.find_all("li")] or [cell.get_text(" ", strip=True)]
                notes[a["href"].rsplit("/", 1)[-1].replace(".html", "")] = " · ".join(re.sub(r"\s+([.,])", r"\1", x) for x in items)
        for tr in (t.find("tbody") or t).find_all("tr", recursive=False):
            a = tr.find("a", href=re.compile(r"/players/"))
            if a is None:
                continue
            pid = a["href"].rsplit("/", 1)[-1].replace(".html", "")
            cells = tr.find_all(["th", "td"], recursive=False)
            row = {"pid": pid, "player": a.get_text(" ", strip=True), "code": code, "franchise": FRANCHISES.get(code, ("",))[0]}
            future = []
            for c, season in zip(cells, seasons):
                if season is None:
                    continue
                v = num(c.get_text(strip=True))
                if v is None:
                    continue
                cls = c.get("class") or []
                opt = "player" if "salary-pl" in cls else "team" if "salary-tm" in cls else "early" if "salary-et" in cls else ""
                future.append(f"{season}:{v}:{opt}")
            gtd = tr.find(["td"], {"data-stat": "remain_gtd"})
            row["future"] = ";".join(future)
            row["guaranteed"] = num(gtd.get_text(strip=True)) if gtd is not None else (num(cells[-1].get_text(strip=True)) if cells else None)
            row["notes"] = notes.get(pid, "")
            out.append(row)
    return out


def write(name: str, rows_: list[dict]):
    DATA.mkdir(parents=True, exist_ok=True)
    path = DATA / name
    if not rows_:
        print(f"  {name}: no rows")
        return
    keys = list(rows_[0].keys())
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows_)
    print(f"  {name}: {len(rows_):,} rows")


def player_from_cache(pid: str):
    s = page(f"/players/{pid[0]}/{pid}.html", PLAYER_PARTS)
    return None if s is None else parse_player(pid, s)


def missing_pages(seasons: list[int]) -> list[str]:
    """Pages the CSVs need that fetch_bbref.py hasn't downloaded (known 404s don't count)."""
    cache = Fetcher()
    need = [path for s in seasons for path in season_paths(s)] + ["/contracts/salary-cap-history.html"]
    pids, teams = set(), []
    for s in seasons:  # newest first
        path = season_paths(s)[0]
        html = (cache.get(path) or "") if cache.cached(path) else ""
        pids.update(players_in_totals(html))
        teams = teams or teams_in_totals(html)
    need += [f"/contracts/{t}.html" for t in teams] + [player_path(pid) for pid in sorted(pids)]
    return [path for path in need if not cache.cached(path)]


def main() -> None:
    ap = argparse.ArgumentParser(description="Parse cached Basketball-Reference pages into data/nba/*.csv")
    ap.add_argument("--allow-partial", action="store_true", help="write the CSVs even if pages are missing")
    args = ap.parse_args()
    cur = current_season()
    seasons = list(range(cur, FIRST_SEASON - 1, -1))
    gone = missing_pages(seasons)
    if gone and not args.allow_partial:
        sys.exit(f"{len(gone):,} pages are not in {CACHE} (first: {', '.join(gone[:3])}). Nothing was written. "
                 "Run nba/fetch_bbref.py to download them, or pass --allow-partial.")
    # who to parse: everyone in the seasons' totals pages
    pids, missing = [], []
    seen = set()
    for s in seasons:
        sp = page(f"/leagues/NBA_{bbref_year(s)}_totals.html")
        for r in rows(sp.find("table", id="totals_stats") if sp else None):
            if r.get("_id") and r["_id"] not in seen:
                seen.add(r["_id"]); pids.append(r["_id"])
    players, salaries, stats, txs = [], [], [], []
    with ProcessPoolExecutor(max_workers=os.cpu_count() or 1) as pool:  # parsing is CPU-bound
        for pid, out in zip(pids, pool.map(player_from_cache, pids, chunksize=16)):
            if out is None:
                missing.append(pid)
                continue
            info, sal, st, tx = out
            players.append(info); salaries += sal; stats += st; txs += tx
    team_seasons = [t for s in seasons for t in parse_season(s)]
    cur_codes = sorted({t["code"] for t in team_seasons if t["season"] == cur}) or sorted({t["code"] for t in team_seasons if t["season"] == cur - 1})
    print(f"Parsed {len(players):,} player pages ({len(missing):,} not downloaded yet)")
    write("players.csv", players)
    write("salaries.csv", salaries)
    write("stats.csv", stats)
    write("transactions.csv", txs)
    write("team_seasons.csv", team_seasons)
    write("cap_history.csv", parse_cap())
    write("current_contracts.csv", parse_payrolls(cur_codes))
    unknown = sorted({(x["team_name"], x["season"]) for x in salaries if not x["code"] and x["season"] >= FIRST_SEASON})
    if unknown:
        print("Salary team names with no team code:", unknown[:20])
    (DATA / "parse_status.txt").write_text(f"players_parsed={len(players)}\nplayers_missing={len(missing)}\n")


if __name__ == "__main__":
    main()
