"""Runs one request from address to saved file. Used by the Modal backend and main.py."""

from playwright.sync_api import sync_playwright

from .google_files import GoogleFiles
from .viewer import read_deck


def save_presentation(url: str, files: GoogleFiles, accept_terms: bool = False) -> dict:
    """Returns {"ticker", "type", "link"} and "slides" for a document."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            deck = read_deck(page, url, accept_terms)
        finally:
            browser.close()

    name = f"{deck.ticker} - Roadshow"
    if deck.pdf:
        return {"ticker": deck.ticker, "type": "pdf", "link": files.save_pdf(name, deck.pdf)}
    return {
        "ticker": deck.ticker,
        "type": "doc",
        "link": files.save_slides(name, deck.slides),
        "slides": len(deck.slides),
    }
