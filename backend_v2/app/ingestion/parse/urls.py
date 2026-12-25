"""Finding web addresses in text."""

import re

from app.ingestion.parse.blocks import Link

# With "http://" or "www.", or a domain followed by a path, such as
# github.com/maya. A bare domain is left alone, so that "ASP.NET" isn't a link.
# The lookbehind skips the domain part of an email address.
URL = re.compile(
    r"(?<![\w@./-])"
    r"(?:(?i:https?://|www\.)[^\s<>\"'`]+"
    r"|(?:[a-z0-9-]+\.)+(?:com|org|net|io|dev|ai|app|me|edu)/[^\s<>\"'`]*)"
)


def web_url(address: str) -> str | None:
    """The address as an http(s) URL, or None for mailto:, #anchors and the like."""
    address = address.strip()
    lowered = address.lower()
    if lowered.startswith(("http://", "https://")):
        return address
    if lowered.startswith("www.") or URL.fullmatch(address):
        return f"https://{address}"
    return None


def find_links(text: str) -> list[Link]:
    links = []
    for match in URL.finditer(text):
        found = _trim(match.group())
        if url := web_url(found):
            links.append(Link(found, url))
    return links


def _trim(found: str) -> str:
    """Drop punctuation that belongs to the sentence, not to the address."""
    while found:
        last = found[-1]
        unmatched_bracket = last == ")" and found.count(")") > found.count("(")
        if last in ".,;:!?]}*_" or unmatched_bracket:
            found = found[:-1]
        else:
            break
    return found
