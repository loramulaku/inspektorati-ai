"""Selenium: the pages need nothing from the internet, the font included.

The font used to come from Google: a page stayed blank until Google answered (30 s when the
connection stalled), and every visitor's browser contacted Google. The test browser reaches only
this computer (conftest._new_driver), so these tests run "offline".
"""

from urllib.parse import urlparse

import pytest

FONT = "Inter Variable"


def check_page(app, path, ready):
    app.open(path)
    app.wait_text(ready)
    # every file the page asked for, also one that failed to load
    urls = app.driver.execute_script("return performance.getEntriesByType('resource').map(e => e.name)")
    hosts = {urlparse(url).hostname for url in urls if url.startswith("http")}
    assert hosts == {"localhost"}, f"{path} also contacts {sorted(hosts - {'localhost'})}"
    links = app.driver.execute_script("return [...document.querySelectorAll('head link')].map(l => l.href)")
    assert all(urlparse(link).hostname == "localhost" for link in links), links

    # the page is written in the project's own font, and the text never waits for it
    family = app.driver.execute_script("return getComputedStyle(document.body).fontFamily")
    assert family.split(",")[0].strip("\"' ") == FONT
    app.wait(lambda d: d.execute_script(
        "return [...document.fonts].some(f => f.family.includes(arguments[0]) && f.status === 'loaded')", FONT),
        f"{path}: the font never loaded")
    assert set(app.driver.execute_script("return [...document.fonts].map(f => f.display)")) == {"swap"}


@pytest.mark.parametrize("path, ready", [
    ("/", "Raporto problemin."), ("/kerkese", "Paraqit kërkesë ose ankesë"), ("/kycu", "Mirë se vini"),
])
def test_public_pages_use_nothing_from_the_internet(app, path, ready):
    check_page(app, path, ready)


def test_staff_pages_use_nothing_from_the_internet(app, seed_users):
    director = seed_users["drejtor"]
    app.login(director["email"], director["password"], expect_path="/drejtor")
    check_page(app, "/drejtor/caktimi", "Caktimi i kërkesave")
    check_page(app, "/baza-ligjore", "Baza ligjore")


def test_albanian_and_serbian_letters_are_in_the_font(app):
    """Every letter comes from the project's font files: Albanian, Serbian Latin and Cyrillic."""
    app.open("/")
    app.wait_text("Raporto problemin.")
    for letters in ("ëçËÇ", "čćžšđ", "жђћљњ"):
        loaded = app.driver.execute_async_script(
            "const done = arguments[arguments.length - 1];"
            "document.fonts.load('700 16px \"' + arguments[0] + '\"', arguments[1])"
            ".then(faces => done(faces.filter(f => f.status === 'loaded').length), () => done(0));", FONT, letters)
        assert loaded >= 1, f"no font file for {letters}"
