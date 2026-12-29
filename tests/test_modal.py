"""Calls the Modal functions as plain Python, without Modal's servers."""

import pytest
from fastapi import HTTPException

import modal_scraper
from roadshow import google_files, job

URL = "https://www.retailroadshow.com/deck"
webhook = modal_scraper.webhook.local
scrape = modal_scraper.scrape_roadshow.local


class Files:
    sent = []

    def __init__(self, credentials, folder_id=None):
        self.token = credentials.token

    def owner_email(self):
        if self.token == "expired":
            raise RuntimeError("401")
        return "owner@example.test"

    def email(self, to, subject, text):
        self.sent.append((to, subject))


@pytest.fixture(autouse=True)
def fake_google(monkeypatch):
    Files.sent.clear()
    monkeypatch.setattr(google_files, "GoogleFiles", Files)


@pytest.mark.parametrize(
    "request_body, code",
    [
        ({"url": "https://evil.test/", "access_token": "good"}, 400),
        ({"url": URL}, 401),
        ({"url": URL, "access_token": "expired"}, 401),
    ],
)
def test_refuses_before_starting_a_job(request_body, code):
    with pytest.raises(HTTPException) as refused:
        webhook(request_body)
    assert refused.value.status_code == code


def test_emails_only_the_token_owner(monkeypatch):
    monkeypatch.setattr(job, "save_presentation", lambda *args: {"ticker": "ACME", "type": "pdf", "link": "L"})
    result = scrape(URL, "good")
    assert result == {"status": "success", "ticker": "ACME", "type": "pdf", "link": "L", "email_sent": True}
    assert Files.sent == [("owner@example.test", "Roadshow saved: ACME")]


def test_reports_a_failed_job(monkeypatch):
    def fail(*args):
        raise RuntimeError("No PDF or slides were found.")

    monkeypatch.setattr(job, "save_presentation", fail)
    assert scrape(URL, "good") == {"status": "error", "error": "No PDF or slides were found."}
    assert Files.sent == []
