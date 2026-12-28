"""Smoke test for the built site (_site/), served under /nfl-bag-getters/ like GitHub Pages.

    python build_site.py && pytest tests/test_site_smoke.py

The runtime catches errors thrown while drawing and records them in window.__errors
instead of the console, so every check reads that list as well as page errors.
"""
import functools
import http.server
import os
import tempfile
import threading
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parents[1] / "_site"
SUBPATH = "nfl-bag-getters"


@pytest.fixture(scope="module")
def base_url():
    if not (SITE / "index.html").exists():
        pytest.fail("_site/ is missing; run `python build_site.py` first")
    with tempfile.TemporaryDirectory() as root:
        (Path(root) / SUBPATH).symlink_to(SITE, target_is_directory=True)
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=root)
        handler.log_message = lambda *a: None
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}/{SUBPATH}/"
        server.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        # CHROMIUM_PATH: use an already-installed Chromium instead of Playwright's own download
        b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        yield b
        b.close()


CSP_WATCH = """window.__csp = [];
document.addEventListener('securitypolicyviolation',
  e => window.__csp.push(e.violatedDirective + ' ' + e.blockedURI));"""


def open_page(browser, url, ready=None):
    pg = browser.new_page(viewport={"width": 1200, "height": 900})
    pg.problems = []
    pg.on("pageerror", lambda e: pg.problems.append(f"pageerror: {e}"))
    pg.on("console", lambda m: m.type == "error" and pg.problems.append(f"console: {m.text}"))
    pg.on("requestfailed", lambda r: pg.problems.append(f"request failed: {r.url}"))
    site = url.split("?")[0].rsplit("/", 1)[0] + "/"
    pg.outside = []
    pg.on("request", lambda r: None if r.url.startswith(site) else pg.outside.append(r.url))
    pg.add_init_script(CSP_WATCH)
    pg.goto(url)
    # locator waits, not wait_for_function: polling a JS string needs eval, which the page's CSP blocks
    done = pg.locator(ready) if ready else pg.locator('[data-draw="lede"]', has_text="biggest bag")
    done.wait_for(timeout=20000)
    return pg


@pytest.fixture(scope="module")
def page(base_url, browser):
    pg = open_page(browser, base_url)
    yield pg
    pg.close()


@pytest.fixture(scope="module")
def nba_page(base_url, browser):
    pg = open_page(browser, base_url + "nba.html")
    yield pg
    pg.close()


def assert_clean(page):
    errors = page.evaluate("window.__errors")
    assert errors == [], errors
    assert page.problems == [], page.problems
    assert page.evaluate("window.__csp") == [], "Content-Security-Policy violations"


def test_quarterbacks_view(page):
    assert_clean(page)
    assert page.locator('[data-draw="board"] tr').count() >= 10
    assert page.locator('[data-draw="scatter"] circle').count() > 50
    years = page.locator("#to option").count()
    assert years >= 27, "season options come from data/meta.json"
    assert page.locator('[data-draw="fresh"]').inner_text().startswith("Data through"), "freshness label"
    assert page.outside == [], f"requests outside the site: {page.outside}"


def test_quarterback_page(page):
    page.locator('[data-draw="board"] tr').first.click()
    page.locator("#qb").wait_for(state="visible")
    assert page.locator('[data-draw="qb-name"]').inner_text().strip() not in ("", "—")
    assert page.locator('[data-draw="qb-seasons"] tr').count() >= 1
    assert_clean(page)


def test_teams_view(page):
    page.locator('[data-view="teams"]').click()
    page.locator('[data-draw="sankey"] rect').nth(5).wait_for()
    assert "where the quarterback money went" in page.locator('[data-draw="team-title"]').inner_text()
    assert page.locator('[data-draw="team-table"] tr').count() >= 1
    assert_clean(page)


def test_cap_timeline(page):
    assert page.locator('[data-draw="capchart"] svg > g').nth(3).locator("rect").count() >= 26, "a cap bar a season, none in 2010"
    moves = page.locator('[data-draw="cap-moves"]').inner_text()
    assert "2010" in moves and "No salary cap" in moves, "the uncapped year is listed"
    assert "2021" in moves and "−7.9%" in moves, "the COVID-19 drop is listed"
    chart = page.locator('[data-draw="capchart"]')
    chart.scroll_into_view_if_needed()
    chart.locator("svg > g").last.locator("rect").nth(25).hover()
    assert "2024" in chart.locator(".bg-tip").inner_text()
    assert_clean(page)


@pytest.mark.parametrize("path", ["", "nba.html"])
def test_phone_width(base_url, browser, path):
    pg = browser.new_page(viewport={"width": 375, "height": 812})
    pg.goto(base_url + path)
    pg.locator('[data-draw="board"] tr').first.wait_for(timeout=20000)
    row = pg.locator('[data-draw="board"] tr').first
    assert row.bounding_box()["y"] < 812, "the first ranking should appear on screen"
    assert row.locator(".bg-mobile-rate").is_visible()
    pg.locator("#more-filters").click()
    assert pg.locator("#minstart").is_visible()
    overflow = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    errors = pg.evaluate("window.__errors")
    pg.close()
    assert overflow <= 0, f"page scrolls sideways by {overflow}px at phone width"
    assert errors == [], errors


def test_nba_players_view(nba_page):
    page = nba_page
    assert_clean(page)
    assert page.locator('[data-draw="board"] tr').count() >= 10
    assert page.locator('[data-draw="scatter"] circle').count() > 50
    assert page.locator("#to option").count() >= 27, "season options come from data/nba/meta.json"
    assert page.locator("#to option").first.inner_text() == "1999-00"
    assert page.locator("#to").input_value() == page.locator("#to option").last.get_attribute("value")
    assert page.locator('[data-draw="fresh"]').inner_text().startswith("Data through"), "freshness label"
    assert page.locator('.bg-sport a[aria-current="page"]').inner_text() == "All players"
    assert page.outside == [], f"requests outside the site: {page.outside}"


def test_nba_cap_timeline(nba_page):
    page = nba_page
    assert page.locator('[data-draw="capchart"] svg > g').nth(3).locator("rect").count() >= 27, "one cap bar a season"
    assert page.locator('[data-draw="cap-table"] tr').count() >= 27
    moves = page.locator('[data-draw="cap-moves"]').inner_text()
    assert "2016-17" in moves and "+34.5%" in moves, "the 2016 cap spike is listed"
    chart = page.locator('[data-draw="capchart"]')
    chart.scroll_into_view_if_needed()
    chart.locator("svg > g").last.locator("rect").nth(17).hover()
    assert "2016-17" in chart.locator(".bg-tip").inner_text()
    assert_clean(page)


def test_nba_player_page(nba_page):
    page = nba_page
    page.locator('[data-draw="board"] tr').first.click()
    page.locator("#player").wait_for(state="visible")
    assert page.locator('[data-draw="pl-name"]').inner_text().strip() not in ("", "—")
    assert page.locator('[data-draw="pl-seasons"] tr').count() >= 1
    page.locator('[data-draw="pl-contracts"] tr').first.wait_for()
    assert_clean(page)


def test_nba_teams_view(nba_page):
    page = nba_page
    page.locator('.bg-sport a[aria-label="Teams"]').click()
    page.locator('[data-draw="sankey"] rect').nth(5).wait_for()
    assert "where the payroll went" in page.locator('[data-draw="team-title"]').inner_text()
    assert page.locator('[data-draw="team-table"] tr').count() >= 1
    assert page.locator('[data-draw="team-bars"] g.row').count() == 30
    assert_clean(page)


@pytest.mark.parametrize("path, name, profile", [
    ("", "Aaron Rodgers", "#qb"), ("nba.html", "Victor Wembanyama", "#player")
])
def test_search_and_deferred_details(base_url, browser, path, name, profile):
    page = browser.new_page()
    requests = []
    page.on("request", lambda req: requests.append(req.url.split("/")[-1]))
    page.goto(base_url + path)
    page.locator('[data-draw="board"] tr').first.wait_for()
    assert "contracts.json" not in requests and "game_log.json" not in requests
    search = page.locator("#pick")
    search.fill("xyzxyzxyz")
    assert "No matching" in page.locator("#pick-status").inner_text()
    search.press("Escape")
    search.fill(name.lower())
    assert page.get_by_role("option", name=name).first.is_visible()
    with page.expect_response("**/game_log.json"):
        with page.expect_response("**/contracts.json"):
            search.press("ArrowDown")
            search.press("Enter")
    page.locator(profile).wait_for()
    assert name in search.input_value()
    search.fill("unfinished")
    search.press("Escape")
    assert name in search.input_value()
    page.go_back()
    page.locator(profile).wait_for(state="hidden")
    assert search.input_value() == ""
    search.fill(name)
    page.locator("#pick-options [role=option]").first.click()
    page.locator(profile).wait_for()
    assert requests.count("contracts.json") == requests.count("game_log.json") == 1
    assert page.evaluate("window.__errors") == []
    page.close()


def test_contract_failure_is_local_and_retryable(base_url, browser):
    page = browser.new_page()
    page.route("**/contracts.json", lambda route: route.fulfill(status=503), times=1)
    page.goto(base_url + "?qb=aaron-rodgers-1085")
    retry = page.get_by_role("button", name="Retry contracts")
    retry.wait_for()
    assert page.locator('[data-draw="board"] tr').count() >= 10
    assert page.locator("#qb").is_visible()
    retry.click()
    page.locator('[data-draw="qb-contracts"] tr').first.wait_for()
    assert not retry.is_visible()
    assert page.evaluate("window.__errors") == []
    page.close()


def test_mobile_sport_menus(base_url, browser):
    pg = browser.new_page(viewport={"width": 320, "height": 720})
    pg.goto(base_url + "value.html")
    sport = pg.locator(".switcher")
    tabs = pg.locator(".bg-sport")
    assert tabs.get_by_role("link").count() == 5
    assert pg.locator("#year").input_value() == "2026"
    sport.locator("summary").click()
    sport.get_by_role("link", name="NBA").click()
    assert "NBA" in sport.locator("summary").inner_text()
    assert tabs.get_by_role("link", name="Quarterbacks").count() == 0
    tabs.get_by_role("link", name="Guards").click()
    pg.locator('[data-draw="board"] tr').first.wait_for()
    assert pg.locator("#pos").input_value() == "G"
    assert tabs.locator('[aria-current="page"]').inner_text() == "Guards"
    sport.locator("summary").click()
    pg.keyboard.press("Escape")
    assert sport.locator("details[open]").count() == 0
    sport.locator("summary").click()
    sport.get_by_role("link", name="NFL").click()
    for label in ["Running backs", "Wide receivers", "Tight ends"]:
        tabs.get_by_role("link", name=label).click()
        pg.locator("#board tbody tr").first.wait_for()
        assert pg.locator("#year").input_value() == "2026"
        assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    pg.close()


@pytest.mark.parametrize("path", ["index", "nba", "rb", "wr", "te", "value"])
def test_phone_table_swipe(base_url, browser, path):
    pg = browser.new_page(viewport={"width": 375, "height": 812}, has_touch=True, is_mobile=True)
    try:
        pg.goto(base_url + path + ".html")
        row = pg.locator("#leaderboard tbody tr, #board tbody tr").first
        row.wait_for()
        row.evaluate("el => el.scrollIntoView({block:'center'})")
        area = pg.locator("#leaderboard .bg-tablewrap, #board").first
        assert area.evaluate("el => el.scrollWidth > el.clientWidth")
        client = pg.context.new_cdp_session(pg)
        y = row.bounding_box()["y"] + 10
        for i, x in enumerate(range(290, 59, -20)):
            client.send("Input.dispatchTouchEvent", {
                "type": "touchMove" if i else "touchStart",
                "touchPoints": [{"x": x, "y": y}],
            })
        client.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        pg.wait_for_function("el => el.scrollLeft > 20", arg=area.element_handle(), timeout=3000)
        for width in (320, 375, 430):
            pg.set_viewport_size({"width": width, "height": 812})
            assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert pg.locator("table:visible").evaluate_all("""tables => tables.every(table => {
                const box = table.closest('#board,.scroll,.bg-tablewrap');
                if (!box) return table.getBoundingClientRect().right <= innerWidth;
                return box.getBoundingClientRect().right <= innerWidth + 1 &&
                    (box.scrollWidth <= box.clientWidth || ['auto','scroll'].includes(getComputedStyle(box).overflowX));
            })""")
    finally:
        pg.close()


@pytest.mark.parametrize("path", ["nba", "index"])
def test_mobile_charts_and_team_tables(base_url, browser, path):
    pg = browser.new_page(viewport={"width": 320, "height": 812}, has_touch=True)
    try:
        pg.goto(base_url + path + ".html")
        pg.locator('[data-draw="board"] tr').first.wait_for()
        for view in ("players", "teams"):
            if view == "teams":
                selector = '.bg-sport a[aria-label="Teams"]' if path == "nba" else '[data-view="teams"]'
                pg.locator(selector).click()
                pg.locator('[data-draw="sankey"] rect').nth(5).wait_for()
            outside = pg.evaluate("""() => Array.from(document.querySelectorAll('body *'))
                .filter(el => el.getBoundingClientRect().right > innerWidth + 1 &&
                    !el.closest('.bg-tablewrap,.bg-chart'))
                .slice(0, 8).map(el => [el.id || el.className, el.getBoundingClientRect().right])""")
            assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), (view, outside)
            unreachable = pg.locator(".bg-chart:visible, .bg-tablewrap:visible, .bg-seg:visible, .bg-sport:visible").evaluate_all("""nodes =>
                nodes.filter(el => el.scrollWidth > el.clientWidth + 1 &&
                    !['auto','scroll'].includes(getComputedStyle(el).overflowX))
                    .map(el => el.dataset.draw || el.className)""")
            assert not unreachable, (view, unreachable)
    finally:
        pg.close()


def check_sticky_names(pg, expected):
    for width in (320, 390, 430):
        pg.set_viewport_size({"width": width, "height": 812})
        tables = pg.locator('table:visible:has(th[data-field="player"]), #board table:visible')
        assert tables.count() == expected
        for table in tables.all():
            result = table.evaluate("""table => {
                const box = table.closest('#board,.bg-tablewrap');
                const head = table.querySelector('th.names,th[data-field="player"]');
                const cell = table.querySelector('td.names,td.bg-name');
                if (!cell) return 'Missing player row';
                const stat = cell.parentElement.lastElementChild;
                box.scrollLeft = 0;
                const start = stat.getBoundingClientRect().left;
                box.scrollLeft = box.scrollWidth;
                const bounds = box.getBoundingClientRect();
                const name = cell.getBoundingClientRect();
                const label = head.getBoundingClientRect();
                const end = stat.getBoundingClientRect();
                const ok = box.scrollLeft > 0 && end.left < start &&
                    Math.abs(label.left - name.left) < 1 &&
                    Math.abs(name.left - bounds.left - box.clientLeft - parseFloat(getComputedStyle(box).paddingLeft)) < 1 &&
                    name.width <= bounds.width / 2 &&
                    end.right <= bounds.right + 1 && end.left >= name.right - 1;
                box.scrollLeft = 0;
                return ok ? null : [table.tBodies[0].dataset.draw, bounds, name, label, end];
            }""")
            assert result is None, (width, result)


@pytest.mark.parametrize("path", ["index", "nba", "rb", "wr", "te", "value"])
def test_sticky_player_names(base_url, browser, path):
    pg = browser.new_page(viewport={"width": 390, "height": 812}, has_touch=True, is_mobile=True)
    try:
        pg.goto(base_url + path + ".html")
        pg.locator("#leaderboard tbody tr, #board tbody tr").first.wait_for()
        if path in ("index", "nba"):
            pg.locator("#contracts").scroll_into_view_if_needed()
            pg.locator('[data-draw="ctable"] td.bg-name').first.wait_for()
            check_sticky_names(pg, 3)
            selector = '.bg-sport a[aria-label="Teams"]' if path == "nba" else '[data-view="teams"]'
            pg.locator(selector).click()
            pg.locator('[data-draw="team-table"] td.bg-name').first.wait_for()
            pg.evaluate("document.getAnimations().forEach(a => { if (a.effect.getTiming().iterations === 1) a.finish() })")
            check_sticky_names(pg, 1)
        else:
            check_sticky_names(pg, 1)
    finally:
        pg.close()
