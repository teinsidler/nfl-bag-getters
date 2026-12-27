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
    football = '<path d="M3 18C2 8 9 2 21 3c1 11-6 19-18 18Zm2-7 8 8m-2-14 8 8M9 15l6-6m-5 2 3 3"/>'
    basketball = '<circle cx="12" cy="12" r="9.5"/><path d="M2.5 12h19M12 2.5v19M5 5q8 7 0 14M19 5q-8 7 0 14"/>'
    groups = [
        ("NFL", football, [("value.html", "Overall value"), ("index.html", "Quarterbacks"),
                           ("rb.html", "Running backs"), ("wr.html", "Wide receivers"),
                           ("te.html", "Tight ends")]),
        ("NBA", basketball, [("nba.html", "NBA players"), ("nba.html?pos=G", "Guards"),
                                ("nba.html?pos=F", "Forwards"), ("nba.html?pos=C", "Centers"),
                                ("nba.html?view=teams", "NBA teams")]),
    ]
    menus = []
    for sport, icon, pages in groups:
        active = ' class="current"' if any(path == current for path, _ in pages) else ''
        links = []
        for path, label in pages:
            selected = ' aria-current="page"' if path == current else ''
            links.append(f'<a href="{path}" aria-label="{label}"{selected}>{label}</a>')
        menus.append(f'<details name="league"{active}><summary>'
                     f'<svg viewBox="0 0 24 24" aria-hidden="true">{icon}</svg>{sport}</summary>'
                     f'<div>{"".join(links)}</div></details>')
    return ('<header class="mast"><div class="mast-inner">'
            '<div class="wordmark"><i aria-hidden="true"></i>Bag Getters</div>'
            '<nav class="bg-sport" aria-label="Dashboards">' + ''.join(menus) +
            '</nav></div></header><script defer src="js/menus.js"></script>')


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
