"""Check every generated page without requiring a browser or network."""
from html.parser import HTMLParser

import build_site


class Dashboard(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.styles = []
        self.nav = False
        self.headings = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "nav":
            self.nav = attrs.get("class") == "bg-sport"
        if self.nav and tag == "a":
            self.links.append(attrs)
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.styles.append(attrs["href"].split("?")[0])
        if tag == "h1":
            self.headings += 1

    def handle_endtag(self, tag):
        if tag == "nav":
            self.nav = False


def test_dashboard_frame(tmp_path, monkeypatch):
    monkeypatch.setattr(build_site, "OUT", tmp_path / "site")
    build_site.main()
    for name in build_site.PAGES:
        page = Dashboard()
        page.feed((build_site.OUT / name).read_text())
        assert page.headings == 1
        expected = (["nba.html", "nba.html?view=teams", "nba.html?pos=G", "nba.html?pos=F",
                     "nba.html?pos=C"] if name == "nba.html" else
                    [path for path in build_site.PAGES if path != "nba.html"])
        assert sorted(a["href"] for a in page.links) == sorted(expected)
        assert [a["href"] for a in page.links if a.get("aria-current") == "page"] == [name]
        assert all(a["aria-label"] for a in page.links)
        assert page.styles[0] == "css/tokens.css"
        assert page.styles[-1] == "css/dashboard.css"
        assert all((build_site.OUT / path).is_file() for path in page.styles)
