"""Links to a player, team or filter setup, and the Back button. Each test opens its own page.

    python build_site.py && pytest tests/test_site_links.py
"""
import re

import pytest

from test_site_smoke import assert_clean, base_url, browser, open_page  # noqa: F401 (fixtures)

# page, id param, an id, the name shown, the name's drawing, the profile's element
NFL = ("", "qb", "aaron-rodgers-1085", "Aaron Rodgers", "qb-name", "#qb")
NBA = ("nba.html", "player", "wembavi01", "Victor Wembanyama", "pl-name", "#player")
BOTH = pytest.mark.parametrize("sport", [NFL, NBA], ids=["nfl", "nba"])


@pytest.fixture
def visit(base_url, browser):  # noqa: F811
    pages = []

    def go(path):
        pages.append(open_page(browser, base_url + path, ready='html:not(.is-loading)'))
        return pages[-1]
    yield go
    for p in pages:
        p.close()


def query(page):
    return page.evaluate("location.search")


@BOTH
def test_player_link(visit, sport):
    path, key, pid, name, draw, box = sport
    page = visit(f"{path}?{key}={pid}&money=cash_adj&from=2024")
    for _ in range(2):  # and again after a reload
        assert page.locator(f'[data-draw="{draw}"]').inner_text() == name
        assert page.locator("#money").input_value() == "cash_adj"
        assert page.locator("#from").input_value() == "2024"
        assert set(query(page)[1:].split("&")) == {f"{key}={pid}", "money=cash_adj", "from=2024"}
        assert_clean(page)
        page.reload()
        page.locator("html:not(.is-loading)").wait_for()


@BOTH
def test_back_and_forward(visit, sport):
    path, key, _, _, draw, box = sport
    page = visit(path)
    assert query(page) == "", "the default view keeps a plain address"
    page.locator('[data-draw="board"] tr').first.click()
    page.locator(box).wait_for(state="visible")
    name, link = page.locator(f'[data-draw="{draw}"]').inner_text(), query(page)
    assert link.startswith(f"?{key}=")
    page.go_back()
    page.locator(box).wait_for(state="hidden")
    assert query(page) == ""
    page.go_forward()
    page.locator(box).wait_for(state="visible")
    assert page.locator(f'[data-draw="{draw}"]').inner_text() == name
    page.locator(f"{box}-close").click()
    page.locator(box).wait_for(state="hidden")
    assert query(page) == ""
    assert_clean(page)


@BOTH
def test_reset_filters_preserves_profile_and_referrer(visit, sport):
    path, key, pid, _, _, box = sport
    page = visit(f"{path}?{key}={pid}&minstart=3&money=cash_adj&ref=mail")
    more = page.locator("#more-filters")
    assert more.inner_text() == "More filters (1)"
    assert page.locator("#advanced").is_hidden()
    more.click()
    assert more.get_attribute("aria-expanded") == "true"
    assert page.locator("#minstart").input_value() == "3"
    page.locator("#reset-filters").click()
    assert page.locator("#minstart").input_value() == "0"
    assert page.locator("#money").input_value() == "cash"
    assert page.locator(box).is_visible()
    assert set(query(page)[1:].split("&")) == {f"{key}={pid}", "ref=mail"}
    assert page.locator("#reset-filters").is_disabled()
    more.click()
    assert page.locator("#advanced").is_hidden()
    assert_clean(page)


@BOTH
def test_filters_do_not_add_history(visit, sport):
    path, key, pid, _, _, box = sport
    page = visit(path)
    before = page.evaluate("history.length")
    page.locator("#money").select_option("dead")
    page.locator('[data-mode="rookie"]').click()
    page.wait_for_url(re.compile("mode=rookie"))
    assert "money=dead" in query(page)
    assert page.evaluate("history.length") == before
    # a filter changed inside a profile goes back with it, even while its menu has focus
    page.locator('[data-draw="board"] tr').first.click()
    page.locator("#money").focus()
    page.locator("#money").select_option("cash_adj")
    page.go_back()
    page.locator(box).wait_for(state="hidden")
    assert page.locator("#money").input_value() == "dead"
    assert_clean(page)


@BOTH
def test_bad_links_fall_back(visit, sport):
    path, key, *_, box = sport
    page = visit(f"{path}?money=junk&perf=__proto__&{key}=nobody&team=Nowhere&view=x&mode=%3Cb%3E&from=1066&to=abc&minstart=7&sort=&ref=mail")
    assert page.locator('[data-draw="board"] tr').count() >= 10
    assert page.locator(box).is_hidden()
    assert query(page) == "?ref=mail", "only parameters that aren't the page's own are left"
    assert_clean(page)
    page = visit(f"{path}?from=2020&to=2010")
    assert (page.locator("#from").input_value(), page.locator("#to").input_value()) == ("2010", "2020")
    assert_clean(page)


@BOTH
def test_team_link(visit, sport):
    path, key, pid, *_, box = sport
    team = "Packers" if key == "qb" else "Spurs"
    page = visit(f"{path}?view=teams&team={team}&from=2015")
    page.locator('[data-draw="sankey"] rect').nth(5).wait_for()
    assert page.locator('[data-draw="team-title"]').inner_text().startswith(team + ":")
    assert page.locator("#team").input_value() == team
    assert_clean(page)
    # a player always opens on the players view
    page = visit(f"{path}?view=teams&{key}={pid}")
    assert page.locator(box).is_visible()
    assert "view=" not in query(page)
    assert_clean(page)


def test_team_with_no_seasons_in_range(visit):
    page = visit("?view=teams&team=Texans&from=1999&to=2000")
    assert_clean(page)
