"""Assemble the static website in _site/ (what GitHub Pages serves).

Copies site/ (pages, styles, scripts, vendored d3) and the dashboard JSON from
data/dashboard/ into _site/data/ (the NBA page's from data/dashboard/nba/ into
_site/data/nba/). Script and style URLs get a ?v=<hash of the file> suffix so
browsers pick up new versions after each deploy.

    python build_site.py            # then: python -m http.server -d _site 8000
"""
import hashlib
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).parent
SRC, DATA, OUT = ROOT / "site", ROOT / "data" / "dashboard", ROOT / "_site"
DATASETS = ["meta", "cap_history", "seasons", "dead_money", "contracts", "players", "team_seasons", "game_log"]
NBA_DATASETS = ["meta", "cap_history", "seasons", "contracts", "players", "team_seasons", "game_log"]
PAGES = ["index.html", "nba.html", "rb.html", "wr.html", "te.html", "value.html"]


def masthead(current):
    tabs = [
        ("value.html", "NFL value", "Value"), ("index.html", "NFL QBs", "QB"),
        ("rb.html", "NFL RBs", "RB"), ("wr.html", "NFL WRs", "WR"),
        ("te.html", "NFL TEs", "TE"), ("nba.html", "NBA players", "NBA"),
    ]
    links = []
    for path, label, short in tabs:
        active = ' aria-current="page"' if path == current else ''
        links.append(f'<a href="{path}" aria-label="{label}"{active}>'
                     f'<span>{label}</span><span>{short}</span></a>')
    return ('<header class="mast"><div class="mast-inner">'
            '<div class="wordmark"><i aria-hidden="true"></i>Bag Getters</div>'
            '<nav class="bg-sport" aria-label="Dashboards">' + ''.join(links) +
            '</nav></div></header>')


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT)
    (OUT / "data").mkdir()
    for position in ("rb", "wr", "te", "value"):
        shutil.copy2(DATA / f"{position}.json", OUT / "data")
    for name in DATASETS:
        shutil.copy2(DATA / f"{name}.json", OUT / "data" / f"{name}.json")
    (OUT / "data" / "nba").mkdir()
    for name in NBA_DATASETS:
        shutil.copy2(DATA / "nba" / f"{name}.json", OUT / "data" / "nba" / f"{name}.json")

    def bust(m: re.Match) -> str:
        path = m.group(2)
        digest = hashlib.sha256((OUT / path).read_bytes()).hexdigest()[:10]
        return f'{m.group(1)}="{path}?v={digest}"'

    for name in PAGES:
        page = OUT / name
        html = page.read_text().replace("<!-- masthead -->", masthead(name))
        page.write_text(re.sub(r'\b(src|href)="((?:css|js|vendor)/[^"?]+)"', bust, html))
    (OUT / ".nojekyll").write_text("")  # serve files as-is
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"Built {OUT} ({size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
