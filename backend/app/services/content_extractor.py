import re

import httpx
import trafilatura

DEFAULT_TIMEOUT = 8.0

_DATE_LINE_RE = re.compile(
    r"^\s*\d{1,2}\s+(?:января|февраля|марта|апреля|мая|июня"
    r"|июля|августа|сентября|октября|ноября|декабря)\s+\d{4}\s*$",
    re.IGNORECASE | re.MULTILINE,
)

_NAV_MARKERS = re.compile(
    r"^(Другие новости|Похожие новости|Читайте также|По теме|Related|Подписывайтесь|"
    r"Поделиться|Комментари[ии]|Реклама|Advertisement)\b",
    re.IGNORECASE | re.MULTILINE,
)


def _clean_content(text: str) -> str:
    if not text:
        return text

    match = _NAV_MARKERS.search(text)
    if match:
        text = text[: match.start()].rstrip()

    lines = text.split("\n")
    cleaned: list[str] = []
    date_run: list[str] = []

    for line in lines:
        if _DATE_LINE_RE.match(line):
            date_run.append(line)
        else:
            if len(date_run) < 3:
                cleaned.extend(date_run)
            date_run = []
            cleaned.append(line)

    if len(date_run) < 3:
        cleaned.extend(date_run)

    text = "\n".join(cleaned)

    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def extract_article(url: str, fallback: str | None = None) -> tuple[str | None, str | None]:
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
        favor_precision=True,
    )
    if not clean:
        return raw_html, fallback

    if fallback and len(clean.strip()) < 400 and len(fallback.strip()) > len(clean.strip()):
        return raw_html, fallback

    clean = _clean_content(clean)
    if fallback and len(clean.strip()) < 200:
        return raw_html, fallback

    return raw_html, clean
