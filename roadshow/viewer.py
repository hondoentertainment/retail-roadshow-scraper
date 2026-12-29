"""Reads one presentation in a Playwright page: its title, its PDF or its slides.

The selectors are best guesses at the viewer's markup. When the site changes, this is the
only file to update; tests/fixtures/viewer.html shows the structure they expect.
"""

from dataclasses import dataclass, field
from typing import List, Optional
from urllib.parse import urljoin

from .links import check_presentation_url, extract_ticker

AGREE_BUTTON = ", ".join(
    f"button:text-is('{label}'), a:text-is('{label}'), input[type=button][value='{label}'], input[type=submit][value='{label}']"
    for label in ("I Agree", "Agree", "I Accept", "Accept", "Agree and Continue")
)
TITLE = "h1, .presentation-title, .company-header, .roadshow-title"
PDF_LINK = "a[href*='.pdf' i], a:has-text('Download PDF')"
SLIDE = ", ".join(
    (
        "#rrsViewMain img",
        "[ui-view='rrsViewMain'] img",
        "[class*='slide' i] img",
        "[class*='viewer' i] img",
        "img[class*='slide' i]",
        "img[src*='slide' i]",
        "canvas",
        "main img",
    )
)
NEXT_BUTTON = ", ".join(
    (
        "button:text-is('Next')",
        "[aria-label='Next' i]",
        "[aria-label='Next slide' i]",
        "button[class*='next' i]",
        "a[class*='next' i]",
        "[ng-click*='next' i]",
    )
)

MAX_SLIDES = 500
MIN_SLIDE_WIDTH = 300
LOAD_TIMEOUT_MS = 20_000
CHANGE_TIMEOUT_MS = 4_000
POLL_MS = 200


class TermsNotAccepted(Exception):
    """The site asks the visitor to accept terms, and the user has not said that they do."""


class NothingFound(Exception):
    """The page opened but had no PDF or slides that this tool recognises."""


@dataclass
class Deck:
    ticker: str
    pdf: Optional[bytes] = None
    slides: List[bytes] = field(default_factory=list)


def _first_visible(page, selector):
    for element in page.query_selector_all(selector):
        if element.is_visible():
            return element
    return None


def _largest_slide(page):
    """The biggest match, so that logos and thumbnails are not taken for the slide."""
    best, best_area = None, 0
    for element in page.query_selector_all(SLIDE):
        box = element.bounding_box() if element.is_visible() else None
        if box and box["width"] >= MIN_SLIDE_WIDTH and box["width"] * box["height"] > best_area:
            best, best_area = element, box["width"] * box["height"]
    return best


def _next_button(page):
    for element in page.query_selector_all(NEXT_BUTTON):
        if (
            element.is_visible()
            and element.is_enabled()
            and element.get_attribute("aria-disabled") != "true"
            and "disabled" not in (element.get_attribute("class") or "").split()
        ):
            return element
    return None


def _wait_for(page, find, timeout_ms):
    for _ in range(max(1, timeout_ms // POLL_MS)):
        found = find()
        if found:
            return found
        page.wait_for_timeout(POLL_MS)
    return None


def _slide_image(page) -> Optional[bytes]:
    slide = _largest_slide(page)
    return slide.screenshot(animations="disabled") if slide else None


def _changed_slide(page, previous: bytes) -> Optional[bytes]:
    """The next slide once it has stopped changing, or None if it never changed."""
    last = previous
    for _ in range(CHANGE_TIMEOUT_MS // POLL_MS):
        page.wait_for_timeout(POLL_MS)
        image = _slide_image(page)
        if image and image != previous and image == last:
            return image
        last = image
    return None


def _read_slides(page) -> List[bytes]:
    first = _slide_image(page)
    if not first:
        return []
    slides = [first]
    while len(slides) < MAX_SLIDES:
        button = _next_button(page)
        if not button:
            break
        button.click()
        image = _changed_slide(page, slides[-1])
        # The same image means the end; the first image means the viewer started over.
        if image is None or image == first:
            break
        slides.append(image)
    return slides


def _read_pdf(page) -> Optional[bytes]:
    link = _first_visible(page, PDF_LINK)
    href = link.get_attribute("href") if link else None
    if not href:
        return None
    address = urljoin(page.url, href)
    try:
        check_presentation_url(address)
    except ValueError:
        return None  # The link comes from the page, so it gets the same check as the user's.
    response = page.request.get(address, max_redirects=0, timeout=60_000)
    body = response.body() if response.ok else b""
    return body if body.startswith(b"%PDF-") else None


def _ready(page):
    return _first_visible(page, AGREE_BUTTON) or _largest_slide(page) or _first_visible(page, PDF_LINK)


def read_deck(page, url: str, accept_terms: bool = False) -> Deck:
    """Opens a presentation and returns its PDF, or its slides when there is no PDF.

    `accept_terms` means the user has read the site's terms and accepts them. Without it,
    a page that asks for agreement raises TermsNotAccepted.
    """
    page.goto(check_presentation_url(url), wait_until="domcontentloaded", timeout=60_000)
    check_presentation_url(page.url)  # A redirect may lead off the site.
    _wait_for(page, lambda: _ready(page), LOAD_TIMEOUT_MS)

    agree = _first_visible(page, AGREE_BUTTON)
    if agree:
        if not accept_terms:
            raise TermsNotAccepted(
                "This presentation asks you to accept its terms. Open it, read them, and confirm that you accept."
            )
        agree.click()
        check_presentation_url(page.url)
        _wait_for(page, lambda: _largest_slide(page) or _first_visible(page, PDF_LINK), LOAD_TIMEOUT_MS)

    heading = _first_visible(page, TITLE)
    deck = Deck(ticker=extract_ticker(heading.inner_text() if heading else "") or extract_ticker(page.title()) or "UNKNOWN")
    deck.pdf = _read_pdf(page)
    if not deck.pdf:
        deck.slides = _read_slides(page)
    if not deck.pdf and not deck.slides:
        raise NothingFound("No PDF or slides were found. The site's layout may have changed.")
    return deck
