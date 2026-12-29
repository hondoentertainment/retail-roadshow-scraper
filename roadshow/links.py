"""Checks on the addresses and titles this tool handles. No third-party imports."""

import re
from typing import Optional
from urllib.parse import urlsplit

SITE = "retailroadshow.com"

_EXCHANGE_TICKER = re.compile(r"\((?:NASDAQ|NYSE(?: AMERICAN)?|AMEX|TSX|OTC):\s*([A-Z]{1,5}(?:\.[A-Z])?)\)", re.IGNORECASE)
_TRAILING_TICKER = re.compile(r"\(([A-Z]{1,5})\)$")


def check_presentation_url(url: object) -> str:
    """Returns the address if it is an https page on RetailRoadshow. Raises ValueError otherwise.

    The browser runs on a server, so any other address would let a caller use it to reach
    places they cannot.
    """
    if not isinstance(url, str) or not url.strip():
        raise ValueError("Enter a presentation address.")
    url = url.strip()
    try:
        parts = urlsplit(url)
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        raise ValueError("That is not a valid address.") from None
    if parts.scheme != "https" or port not in (None, 443) or parts.username or parts.password:
        raise ValueError("Use a plain https:// address.")
    if host != SITE and not host.endswith("." + SITE):
        raise ValueError(f"Only {SITE} presentations are supported.")
    return url


def extract_ticker(title: str) -> Optional[str]:
    """Finds the ticker in titles such as "Acme Corp (NASDAQ: ACME)" or "Acme Corp (ACME)"."""
    title = title.strip()
    match = _EXCHANGE_TICKER.search(title) or _TRAILING_TICKER.search(title)
    return match.group(1).upper() if match else None
