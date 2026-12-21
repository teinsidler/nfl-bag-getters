"""Download the Basketball-Reference pages the NBA dashboard is built from.

Works backwards from the current season to 1999-00 (the same seasons as the NFL side),
so a run that stops early still leaves the most recent seasons complete:

  1. season pages, newest first: player totals, standings, playoff series
  2. the salary cap history and each current team's payroll page (current contracts)
  3. every player who appeared in those seasons, current players first: bio, transactions,
     salary by season, regular-season and playoff totals, advanced stats

Pages are cached gzipped in data/bbref_html/, so reruns only fetch what is missing.
Requests are spaced at least 3.5 seconds apart (robots.txt asks for 3); Basketball-Reference
blocks clients that send more than about 20 a minute, so on HTTP 429 the run stops rather
than retrying.

    python nba/fetch_bbref.py                 # everything missing from the cache
    python nba/fetch_bbref.py --refresh       # also re-download this season's pages and players
    python nba/fetch_bbref.py --limit 50      # at most 50 downloads (for a test run)
    python nba/fetch_bbref.py --only seasons  # one stage: seasons, payrolls, players
"""
from __future__ import annotations

import argparse
import gzip
import random
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import CACHE, FIRST_SEASON, MULTI_TEAM, bbref_year, current_season, label  # noqa: E402

BASE = "https://www.basketball-reference.com"
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
MIN_INTERVAL = 3.5   # seconds between requests
JITTER = 0.8


class Blocked(Exception):
    pass


class Fetcher:
    def __init__(self, refresh_paths: set[str] | None = None, limit: int | None = None):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.refresh_paths = refresh_paths or set()
        self.limit = limit
        self.downloads = 0
        self.last = 0.0

    def cache_path(self, path: str) -> Path:
        return CACHE / (path.strip("/") + ".gz")

    def cached(self, path: str) -> bool:
        p = self.cache_path(path)
        return (p.exists() or p.with_suffix(".404").exists()) and path not in self.refresh_paths

    def get(self, path: str) -> str | None:
        """Page HTML from the cache or the site; None for a page that doesn't exist."""
        p = self.cache_path(path)
        if self.cached(path):
            return gzip.decompress(p.read_bytes()).decode("utf-8") if p.exists() else None
        if self.limit is not None and self.downloads >= self.limit:
            raise StopIteration
        for attempt in range(3):
            wait = self.last + MIN_INTERVAL + random.uniform(0, JITTER) - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            try:
                r = self.session.get(BASE + path, timeout=45)
            except requests.RequestException as e:
                print(f"  retry {attempt + 1} for {path} ({e})", flush=True)
                time.sleep(10 * (attempt + 1))
                continue
            if r.status_code == 429:
                raise Blocked(f"HTTP 429 on {path}: Basketball-Reference is rate-limiting this client. "
                              "Wait (blocks can last up to a day) and rerun; cached pages are kept.")
            if r.status_code == 404:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.with_suffix(".404").write_text("")
                self.downloads += 1
                return None
            if r.status_code >= 500:
                print(f"  retry {attempt + 1} for {path} (HTTP {r.status_code})", flush=True)
                time.sleep(15 * (attempt + 1))
                continue
            r.raise_for_status()
            r.encoding = "utf-8"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(gzip.compress(r.text.encode("utf-8")))
            self.downloads += 1
            return r.text
        raise RuntimeError(f"failed to fetch {path}")


def season_paths(season: int) -> list[str]:
    y = bbref_year(season)
    return [f"/leagues/NBA_{y}_totals.html", f"/leagues/NBA_{y}.html", f"/playoffs/NBA_{y}.html"]


ROW_ID = re.compile(r'data-append-csv="([a-z0-9.\'-]+)"')
TEAM = re.compile(r'data-stat="team_name_abbr"[^>]*>(?:<a[^>]*>)?([A-Z0-9]{3})')


def players_in_totals(html: str) -> list[str]:
    """Player ids in a season totals page, in page order, without duplicates."""
    seen, out = set(), []
    for pid in ROW_ID.findall(html):
        if pid not in seen:
            seen.add(pid)
            out.append(pid)
    return out


def teams_in_totals(html: str) -> list[str]:
    return sorted({t for t in TEAM.findall(html) if t not in MULTI_TEAM})


def player_path(pid: str) -> str:
    return f"/players/{pid[0]}/{pid}.html"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refresh", action="store_true", help="re-download this season's pages, payrolls and current players")
    ap.add_argument("--limit", type=int, help="stop after this many downloads")
    ap.add_argument("--only", choices=["seasons", "payrolls", "players"])
    ap.add_argument("--first", type=int, default=FIRST_SEASON, help="earliest season (start year), default %(default)s")
    args = ap.parse_args()

    cur = current_season()
    seasons = list(range(cur, args.first - 1, -1))  # newest first
    refresh = set()
    f = Fetcher(limit=args.limit)
    started = time.monotonic()

    def stage(name: str) -> bool:
        return args.only in (None, name)

    try:
        # 1. season pages
        totals = {}
        if args.refresh:
            refresh.update(season_paths(cur))
            refresh.add("/contracts/salary-cap-history.html")
        f.refresh_paths = refresh
        for s in seasons:
            for path in season_paths(s):
                if path.endswith("_totals.html") or stage("seasons"):
                    html = f.get(path)
                    if path.endswith("_totals.html"):
                        totals[s] = html or ""
            if stage("seasons"):
                print(f"season {label(s)}: {len(players_in_totals(totals[s]))} players", flush=True)

        # 2. cap history and current payrolls
        if stage("payrolls"):
            f.get("/contracts/salary-cap-history.html")
            f.get("/contracts/players.html")
            teams = teams_in_totals(totals[cur]) or teams_in_totals(totals[cur - 1])
            if args.refresh:
                refresh.update(f"/contracts/{t}.html" for t in teams)
                refresh.add("/contracts/players.html")
            for t in teams:
                f.get(f"/contracts/{t}.html")
            print(f"payrolls: {len(teams)} teams", flush=True)

        # 3. players, most recent season first
        if stage("players"):
            order, seen = [], set()
            for s in seasons:
                for pid in players_in_totals(totals[s]):
                    if pid not in seen:
                        seen.add(pid)
                        order.append((pid, s))
            if args.refresh:
                refresh.update(player_path(pid) for pid, s in order if s == cur)
            todo = [(pid, s) for pid, s in order if not f.cached(player_path(pid))]
            print(f"players: {len(order)} in {label(seasons[-1])} to {label(cur)}, {len(todo)} to download "
                  f"(~{len(todo) * (MIN_INTERVAL + JITTER / 2) / 60:.0f} min)", flush=True)
            for i, (pid, s) in enumerate(todo, 1):
                f.get(player_path(pid))
                if i % 50 == 0 or i == len(todo):
                    rate = (time.monotonic() - started) / max(f.downloads, 1)
                    print(f"  [{i}/{len(todo)}] through players last seen in {label(s)}; "
                          f"~{(len(todo) - i) * rate / 60:.0f} min left", flush=True)
    except StopIteration:
        print(f"Stopped at --limit {args.limit}.")
    except Blocked as e:
        print(f"STOPPED: {e}")
        sys.exit(2)
    print(f"Done: {f.downloads} downloads in {(time.monotonic() - started) / 60:.1f} min. Cache: {CACHE}")


if __name__ == "__main__":
    main()
