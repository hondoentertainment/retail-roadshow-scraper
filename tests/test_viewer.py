"""Runs the real browser code against a local copy of the viewer's structure. Nothing leaves the machine."""

import os
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from roadshow import viewer
from roadshow.google_files import png_size

SITE = "https://www.retailroadshow.com/"
HTML = (Path(__file__).parent / "fixtures" / "viewer.html").read_text()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        yield browser
        browser.close()


@pytest.fixture
def page(browser, monkeypatch):
    monkeypatch.setattr(viewer, "LOAD_TIMEOUT_MS", 1500)
    monkeypatch.setattr(viewer, "CHANGE_TIMEOUT_MS", 2400)
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.route("**/*", lambda route: route.abort())
    page.route(SITE + "deck**", lambda route: route.fulfill(body=HTML, content_type="text/html"))
    yield page
    page.close()


def test_reads_every_slide_and_skips_the_logo(page):
    deck = viewer.read_deck(page, SITE + "deck", accept_terms=True)
    assert deck.ticker == "ACME"
    assert deck.pdf is None
    assert len(deck.slides) == len(set(deck.slides)) == 3
    assert {png_size(slide) for slide in deck.slides} == {(800, 450)}


def test_stops_when_the_viewer_starts_over(page):
    assert len(viewer.read_deck(page, SITE + "deck?loop", accept_terms=True).slides) == 3


def test_does_not_accept_terms_for_the_user(page):
    with pytest.raises(viewer.TermsNotAccepted):
        viewer.read_deck(page, SITE + "deck")
    assert page.locator("#terms").is_visible()


def test_says_so_when_there_is_nothing_to_read(page):
    with pytest.raises(viewer.NothingFound):
        viewer.read_deck(page, SITE + "deck?empty", accept_terms=True)


def test_prefers_the_pdf(page, monkeypatch):
    asked = []

    class Response:
        ok = True

        def body(self):
            return b"%PDF-1.7 test"

    monkeypatch.setattr(type(page.request), "get", lambda self, url, **options: asked.append(url) or Response())
    deck = viewer.read_deck(page, SITE + "deck?pdf=/files/acme.pdf", accept_terms=True)
    assert deck.pdf == b"%PDF-1.7 test"
    assert deck.slides == []
    assert asked == [SITE + "files/acme.pdf"]


def test_does_not_fetch_a_pdf_from_another_site(page, monkeypatch):
    monkeypatch.setattr(type(page.request), "get", lambda *args, **options: pytest.fail("fetched"))
    with pytest.raises(viewer.NothingFound):
        viewer.read_deck(page, SITE + "deck?pdf=http://169.254.169.254/x.pdf", accept_terms=True)


def test_refuses_a_page_that_leads_off_the_site(page):
    page.route(
        SITE + "moved",
        lambda route: route.fulfill(body="<script>location = 'https://evil.test/'</script>", content_type="text/html"),
    )
    page.route("https://evil.test/", lambda route: route.fulfill(body=HTML, content_type="text/html"))
    with pytest.raises((ValueError, viewer.NothingFound)):
        viewer.read_deck(page, SITE + "moved", accept_terms=True)
