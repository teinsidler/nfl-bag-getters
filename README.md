# NFL Bag Getters

How much do teams pay for production? This project lines up what players were paid with
what they did on the field and ranks who got the biggest bag per touchdown, per win share,
per win, per start and more. It covers two leagues, on the same pay-versus-production model:

- **NFL quarterbacks:** pay from [Over The Cap](https://overthecap.com), production from
  [nflverse](https://github.com/nflverse). The plan is to keep building out to more positions
  (running backs, receivers, edge rushers and so on).
- **NBA players:** salaries, contracts and stats from
  [Basketball-Reference](https://www.basketball-reference.com), this season's games from
  [sportsdataverse](https://github.com/sportsdataverse). Same seasons as the NFL side
  (1999-2000 on); all positions, since every NBA player plays both ends.

## The dashboard

**Live site: https://teinsidler.github.io/nfl-bag-getters/**

Two pages, NFL quarterbacks (`index.html`) and NBA players (`nba.html`), linked by a switch
above the title. Each has two views:

- **Players (Quarterbacks on the NFL page):** pay vs production leaderboards, a scatter
  against the league rate, playoff tables, dead money, contract tables and a profile per
  player with season-by-season money and production and this season's game log.
  NFL production: TDs, yards, EPA, starts, wins, WPA, turnovers and more. NBA production:
  win shares, points, VORP, games, starts, minutes, rebounds, assists, 3-pointers and
  turnovers, from the regular season, the playoffs or both. NBA filters: position, seasons
  as a starter, championships and minimum minutes.
- **Teams:** a Sankey of where each franchise's money went for a season or a range of
  seasons, from deal type through role to player, colored by role, deal type or how the
  player arrived (drafted, signed, traded for). NFL roles: starter, spot starter, backup,
  dead cap. NBA roles: starter, rotation, bench, didn't play, dead money after a waiver;
  NBA deal types: rookie, max-level, veteran, near-minimum.
- **Salary cap timeline (both pages, both views):** the cap each season beside the most any
  player was paid (and, for the NBA, the median salary), its big moves (a rise of 10% or more,
  a fall, a flat year, or no cap at all, as in the NFL's 2010) with what drove them and the
  biggest deals that started that season. Each player's salary chart shades the same seasons,
  so a pay jump can be read against the cap jump behind it. `site/js/cap.js` draws it for both
  pages; each page's `core.js` sets `BG.CAP` (season labels, which deals count as new).

It is a static site: plain HTML, CSS and JavaScript in `site/` (no build tools), with d3
vendored in `site/vendor/`. `site/js/runtime.js` loads a page's JSON and redraws its views
when a control changes: `site/js/views/` for the NFL page (data in `data/dashboard/`),
`site/js/nba/` for the NBA page (data in `data/dashboard/nba/`, named in
`site/js/nba/config.js`). `site/js/shared.js` holds the formatting and motion helpers both
use. Season ranges and the current salary cap come from each page's `meta.json`, so a new
season needs no front-end edits.

The address bar holds the current view, so any player, team or filter setup can be shared as a
link (`?qb=aaron-rodgers-1085&money=cap&from=2010`, `nba.html?view=teams&team=Spurs`) and Back
works. Only settings that differ from the defaults appear, and values a page doesn't offer are
ignored. `runtime.js` handles this for both pages.

Ongoing work is tracked in [`planning/REFACTOR_PLAN.md`](planning/REFACTOR_PLAN.md).

### Run it locally

```bash
python3 build_site.py                  # assembles _site/ from site/ + data/dashboard/
python3 -m http.server -d _site 8000   # then open http://localhost:8000
```

### Test

```bash
pip install -r requirements-dev.txt && python -m playwright install chromium
python3 build_site.py && python -m pytest tests/
```

The smoke test serves `_site/` under `/nfl-bag-getters/` (as GitHub Pages does) and fails on
any page error, failed request or error caught while drawing.

### Publish

Every push to `main` that touches `site/`, `data/dashboard/` or the build runs
`.github/workflows/deploy.yml`: build, smoke test, deploy to GitHub Pages.

### Offline copy

```bash
python3 export_standalone.py   # writes qb_bag_getters.html, ~4.6 MB, opens without a server
```

The offline copy is the NFL page only.

## Data pipeline (NFL)

Requires Python 3.9+ (`pip install -r requirements.txt`). Run in this order:

| Step | Script | Writes |
| --- | --- | --- |
| 1 | `fetch_qb_contracts.py` | `data/qb_contracts.csv`, `data/qb_players.csv` (OTC QB contract history) |
| 2 | `fetch_qb_stats.py` | `data/qb_season_stats.csv` (nflverse season stats, 1999+) |
| 3 | `add_rookie_contracts.py` | adds rookie year and nflverse ids to the step 1 files |
| 4 | `fetch_qb_profiles.py` | `data/otc_profile_*.csv` (each QB's OTC profile; raw HTML cached) |
| 5 | `fix_profile_quirks.py` | `data/otc_profile_*_clean.csv` (applies `data/manual_overrides.csv`) |
| 6 | `fetch_qb_wins.py` | `data/qb_game_starts.csv`, `data/qb_season_wins.csv` (records, Vegas lines, playoffs) |
| 7 | `fetch_qb_pbp_stats.py` | `data/qb_season_pbp.csv` (WPA, turnovers, comebacks; ~0.5 GB download) |
| 8 | `fetch_weekly.py` | `data/qb_week_games.csv`, `data/qb_current_team.csv`, `data/trades.csv` (this season's game logs, current teams, trades) |
| 9 | `build_dashboard_data.py` | `data/dashboard/*.json` (what the site reads, incl. `meta.json` and `game_log.json`) |

**During the season,** one command refreshes everything that changes week to week (games,
stats, play-by-play, game logs, rosters, trades) and rebuilds the site data:

```bash
python3 refresh_current_season.py   # then commit data/ and push; the site redeploys itself
```

It does not re-scrape Over The Cap; run `fetch_qb_profiles.py --refresh` and step 5 for new
contracts. The site header shows the last game in the data and the refresh date.

Downloads are cached under `data/nflverse_cache/` and `data/otc_profiles_html/`, which
are not committed.

Each March, update `LEAGUE_CAP` in `build_dashboard_data.py` to the new league cap. The cap
timeline (`cap_history.json`) scales it back through Over The Cap's inflation factors, which
reproduces the published caps; the notes on what drove a big move are `CAP_NOTES` in the same
script.

## Data pipeline (NBA)

The scripts live in `nba/`. Run in this order:

| Step | Script | Writes |
| --- | --- | --- |
| 1 | `nba/fetch_bbref.py` | `data/bbref_html/` (cached Basketball-Reference pages: seasons, payrolls, players) |
| 2 | `nba/parse_bbref.py` | `data/nba/*.csv`: players, salaries, stats, transactions, team seasons, cap history, current contracts |
| 3 | `nba/fetch_game_logs.py` | `data/nba/game_log.csv` (this season's box scores from sportsdataverse) |
| 4 | `nba/build_dashboard_data.py` | `data/dashboard/nba/*.json` (what `nba.html` reads) |

Step 1 works backwards from the current season to 1999-2000, so a run that stops early still
leaves the latest seasons complete. Basketball-Reference asks for at least 3 seconds between
requests and blocks clients that send more than about 20 a minute, so the fetcher waits 3.5
seconds or more between requests and stops on HTTP 429 (blocks can last a day; rerun later and
it picks up from the cache). A first full run downloads about 2,800 pages, around three hours.
The cache is not committed, so a new machine needs that full run once; until it finishes, step 2
stops without touching `data/nba/` (`--allow-partial` overrides that).
The fetcher never requests the game-log, splits, on/off, lineup or shooting pages that Basketball-Reference's
robots.txt rules out; game logs come from sportsdataverse instead.

**Daily updates**

The Refresh NBA data workflow runs at 8:17 a.m. Eastern every day. It follows
daylight saving time. For a catch-up, use Run workflow on main. For a local
rebuild, use Python 3.11 with requirements.txt and requirements-dev.txt installed.

```bash
python3 nba/daily.py
```

The daily job uses committed CSV history, league totals, advanced stats,
standings, cap history, all 30 payrolls and sportsdataverse box scores. It
requests player pages for new team appearances and changed payroll terms.
It needs no archived HTML, paid API or model. Missing players, inconsistent
feeds or failed tests block publication. The next run retries from the last
committed snapshot. No changes means no data commit or Pages deployment.
The older `nba/refresh_current_season.py` command remains available with a full cache.

The salary cap comes from Basketball-Reference's cap history, so a new
season needs no edits. The notes on what drove a big cap move are `CAP_NOTES` in
`nba/build_dashboard_data.py`; add one when a new CBA or media deal moves the cap. `data/bbref_html/` and `data/sdv_cache/` are not committed.

## Coverage and caveats

### NFL

- Stats start in 1999 (nflverse play-by-play). Paid seasons before that have no production.
- Trades and pickups: when a quarterback changes teams mid-season, Over The Cap files the
  season under his last team. The Teams view credits each team with the starts he made there
  and the money it paid him before the move (OTC lists that as dead money). Trades come from
  nflverse's trades list, which lags in-season, backed up by OTC's "Traded" contract status.
- When a quarterback is released mid-season, Over The Cap drops that season from his history and
  lists the pay as dead money. If he played for that team that year, the dashboard counts it as
  his season's pay, beside his stats.
- Over The Cap has no season history for rookies until their first season ends. Their first
  season's pay comes from their contract's cash due for the full year, and only where it agrees
  with their career earnings.
- A game's "starter" is the QB who took most of the snaps, so rest-game records can differ
  slightly from Pro-Football-Reference.
- Contract figures are Over The Cap's. Cash paid includes signing bonuses in the year paid;
  cap numbers prorate them.
- The cap timeline's "most paid to a QB" is the most cash any quarterback in this data was
  paid. Before about 2012 the data holds only quarterbacks whose careers reached Over The
  Cap's records, so a few earlier top earners may be missing.

### NBA

- Salaries are Basketball-Reference's season-by-season figures, which it describes as a mix
  of salaries and cap figures. This season's come from its team payroll pages, since player
  salary histories stop at last season.
- Basketball-Reference lists a traded player's season under the team the trade sent him to.
  The dashboard splits it between the teams by the days of the regular season he spent with
  each (salary is paid out over the season), so totals still add up to what was paid.
- Contracts are pieced together from each player's transaction list (draft, signing,
  extension, two-way deal) and what each season paid. Some deals are missing from those lists,
  so seasons after a rookie deal with no recorded contract show as "Not on record". Contract
  totals are what was paid, not the value announced at signing.
- Dead money is salary paid by a team that had already waived the player (including later
  seasons of a stretched salary). Traded salary moves with the player, so trades leave none.
  A team he played for that season counts its pay as live, even if it waived him mid-season.
- Deal types are set per season: a first-round pick's four rookie-scale seasons (or a
  second-round or undrafted player's first contract) are rookie deals; after that, 22% of the
  cap or more is max-level pay and 2.4% or less is near-minimum pay.
- Seasons with no salary on record are left out of the money rankings. Most seasons miss 5 to
  25 players who played (10-day contracts and other short stints); from 2017-18 on it is 40 to
  85, mostly two-way contracts, whose pay Basketball-Reference doesn't list. 2013-14 is the
  outlier: it misses 84 players, mostly minimum and non-guaranteed deals, so that season's
  median salary reads high.
- The cap timeline has the cap only: Basketball-Reference has no history of the luxury tax
  line or the aprons. Its highest and median salary count each player once a season and
  leave dead money out.

`research/` holds one-off analyses, such as how fourth-quarter comebacks and
game-winning drives are detected.

## Credits

- NFL contract data: [Over The Cap](https://overthecap.com)
- NFL stats, play-by-play and game data: [nflverse](https://github.com/nflverse)
- NBA salaries, contracts, stats, standings and transactions:
  [Basketball-Reference](https://www.basketball-reference.com) (Sports Reference)
- NBA box scores and player id crosswalk: [sportsdataverse](https://github.com/sportsdataverse)
  (CC BY 4.0)

## NFL refresh and publishing

Run `python refresh_current_season.py` from the repository root using Python 3.11
with `python -m pip install -r requirements.txt -r requirements-dev.txt`.
The job uses public nflverse releases and existing QB contract tables. It does not
call an AI service. It reuses historical season and play-by-play summaries, fetches
current stats once for all four positions and updates RB, WR and TE costs from
bulk contract histories. QB contract corrections still use the separate OTC profile process.

The Refresh NFL data workflow runs Tuesdays and Fridays at 15:35 UTC from
September through February. Run it manually on main for a catch-up. If games,
weekly stats and play-by-play disagree, review the log and retry once the feeds
have caught up. Final scores ahead of both stats feeds wait until those games appear.
The workflow tests the site before committing tracked data and explicitly dispatches
Deploy site because a bot push does not trigger a push workflow. Pull requests
cannot run the publishing job. The 2026 dashboards use annual costs and
season-to-date regular-season production with the same workload thresholds
as prior seasons. Review the QB contract year and thresholds before the 2027 rollover.
