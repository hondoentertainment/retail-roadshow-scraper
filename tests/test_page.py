"""Uses the web page in a browser with Google sign-in and the API replaced by stand-ins."""

import base64
import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

PAGE = (Path(__file__).parent.parent / "public" / "index.html").read_text()
SITE = "https://app.test/"
CLAIMS = base64.urlsafe_b64encode(json.dumps({"name": "Sam", "email": "sam@example.test"}).encode()).decode()
GOOGLE = """
window.google = { accounts: {
  id: {
    initialize({ callback }) { window.signIn = () => callback({ credential: 'h.%s.s' }); },
    renderButton() {}, disableAutoSelect() {},
  },
  oauth2: { initTokenClient: ({ callback }) => ({
    requestAccessToken: () => callback({ access_token: 'token', expires_in: 3600 }),
  }) },
} };
""" % CLAIMS.rstrip("=")


@pytest.fixture
def page():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        page = browser.new_page()
        page.route("**/*", lambda route: route.abort())
        page.route(SITE, lambda route: route.fulfill(body=PAGE, content_type="text/html"))
        page.route("https://accounts.google.com/gsi/client", lambda route: route.fulfill(body=GOOGLE, content_type="text/javascript"))
        page.goto(SITE)
        yield page
        browser.close()


def answer(page, *replies):
    """Replies to API calls in order and returns the request bodies."""
    replies, seen = list(replies), []

    def reply(route):
        seen.append(route.request.post_data_json if route.request.method == "POST" else route.request.url)
        status, body = replies.pop(0)
        route.fulfill(status=status, json=body)

    page.route("**/api**", reply)
    return seen


def submit(page):
    page.evaluate("signIn()")
    page.get_by_label("Presentation URL").fill("https://www.retailroadshow.com/deck")
    page.get_by_role("checkbox").check()
    page.get_by_role("button", name="Save to Drive").click()


def test_saves_a_deck_and_links_to_it(page):
    link = "https://docs.google.com/document/d/1/edit"
    seen = answer(
        page,
        (202, {"status": "queued", "job_id": "fc-1"}),
        (200, {"status": "running"}),
        (200, {"status": "success", "ticker": "ACME", "type": "doc", "slides": 12, "link": link}),
    )
    submit(page)
    expect(page.get_by_role("status")).to_contain_text("Saved 12 slides for ACME.", timeout=15_000)
    expect(page.get_by_role("link", name="Open it in Google Drive")).to_have_attribute("href", link)
    assert seen[0]["accept_terms"] is True
    assert seen[1:] == [SITE + "api?job_id=fc-1"] * 2


def test_terms_must_be_accepted(page):
    seen = answer(page)
    page.evaluate("signIn()")
    page.get_by_label("Presentation URL").fill("https://www.retailroadshow.com/deck")
    page.get_by_role("button", name="Save to Drive").click()
    assert seen == []


def test_an_expired_sign_in_returns_to_the_sign_in_screen(page):
    answer(page, (401, {"error": "Sign in again."}))
    submit(page)
    expect(page.get_by_text("Sign in with Google to save")).to_be_visible()
    assert page.evaluate("sessionStorage.length") == 0


def test_errors_are_shown_as_text(page):
    answer(page, (400, {"error": "<img src=x onerror=alert(1)>"}))
    submit(page)
    expect(page.get_by_role("status")).to_contain_text("<img src=x")
