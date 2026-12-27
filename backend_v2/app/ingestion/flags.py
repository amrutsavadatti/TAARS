"""Details an owner may or may not want shared. They are pointed out, not removed."""

import re

_PATTERNS = {
    "phone number": re.compile(
        r"(?<!\w)\+\d[\d ().-]{7,}\d|\(\d{3}\)\s?\d{3}[ .-]?\d{4}|\b\d{3}[.-]\d{3}[.-]\d{4}\b|\b\d{10}\b"
    ),
    "home address": re.compile(
        r"\b\d{1,5} (?:[A-Z]\w+ ){1,4}(?:Street|St|Road|Rd|Avenue|Ave|Lane|Drive|Boulevard|Blvd)\b"
        r"|\b[A-Z]{2} \d{5}\b"
    ),
}


def flags(text: str) -> list[str]:
    return [name for name, pattern in _PATTERNS.items() if pattern.search(text)]
