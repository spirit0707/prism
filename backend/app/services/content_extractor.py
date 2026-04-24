import httpx
import trafilatura

DEFAULT_TIMEOUT = 15.0


def extract_article(url: str, fallback: str | None = None) -> tuple[str | None, str | None]:
    """Fetch the page and extract clean text. Returns (raw_html, clean_text).

    Falls back to the RSS summary if extraction fails.
    """
    try:
        response = httpx.get(
            url,
            timeout=DEFAULT_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (PrismBot/0.1)"},
        )
        response.raise_for_status()
        raw_html = response.text
    except (httpx.HTTPError, httpx.TimeoutException):
        return None, fallback

    clean = trafilatura.extract(
        raw_html,
        include_comments=False,
        include_tables=False,
        favor_recall=True,
    )
    if not clean:
        return raw_html, fallback
    return raw_html, clean
