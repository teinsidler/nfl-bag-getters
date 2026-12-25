"""Refresh the NBA data that changes during the season, then rebuild the site data.

    python nba/refresh_current_season.py      # then commit data/ and push to publish

Re-downloads this season's Basketball-Reference pages (player totals, standings, playoffs),
the salary cap history, every team's payroll page and the page of every player who has played
this season (about 35 minutes at Basketball-Reference's rate limit), then this season's game
logs from sportsdataverse, and rebuilds data/dashboard/nba/*.json (including meta.json's
"data through" and "refreshed" dates). Pages for past seasons and players are not re-fetched.
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STEPS = [
    [HERE / "fetch_bbref.py", "--refresh"],   # this season's pages, payrolls and players
    [HERE / "parse_bbref.py"],                # cached pages -> data/nba/*.csv
    [HERE / "fetch_game_logs.py"],            # this season, game by game
    [HERE / "build_dashboard_data.py"],       # site data
]

sys.path.insert(0, str(ROOT))
from refresh_guard import protect

with protect(ROOT / "data", nba=True):
    for script, *args in STEPS:
        print(f"\n=== {script.name} {' '.join(args)}", flush=True)
        r = subprocess.run([sys.executable, str(script), *args], cwd=ROOT)
        if r.returncode == 2 and script.name == "fetch_bbref.py":
            sys.exit("Basketball-Reference is rate-limiting this client; wait and rerun (cached pages are kept).")
        if r.returncode:
            sys.exit(r.returncode)
subprocess.run([sys.executable, str(ROOT / "build_site.py")], check=True, cwd=ROOT)
print("\nDone. Review `git diff --stat data/`, then commit and push to publish.")
