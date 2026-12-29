import pytest

from roadshow.links import check_presentation_url, extract_ticker


@pytest.mark.parametrize("url", ["https://retailroadshow.com/x", " https://www.retailroadshow.com/a?b=1#c "])
def test_accepts_presentations(url):
    assert check_presentation_url(url) == url.strip()


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        5,
        "http://retailroadshow.com/",
        "https://example.com/",
        "https://notretailroadshow.com/",
        "https://retailroadshow.com.evil.test/",
        "https://evil.test/retailroadshow.com",
        "https://user@retailroadshow.com/",
        "https://retailroadshow.com@evil.test/",
        "https://retailroadshow.com:8080/",
        "https://retailroadshow.com:port/",
        "https://169.254.169.254/latest/meta-data",
        "file:///etc/passwd",
    ],
)
def test_refuses_everything_else(url):
    with pytest.raises(ValueError):
        check_presentation_url(url)


@pytest.mark.parametrize(
    "title, ticker",
    [
        ("Acme Corp (NASDAQ: ACME)", "ACME"),
        ("Acme Corp (nyse:ac) Roadshow", "AC"),
        ("Berkshire (NYSE: BRK.B)", "BRK.B"),
        ("Acme Corp (ACME) ", "ACME"),
        ("Acme Corp (Draft)", None),
        ("Acme Corp", None),
    ],
)
def test_extract_ticker(title, ticker):
    assert extract_ticker(title) == ticker
