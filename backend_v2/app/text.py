"""Matching names in text."""

import re


def plain(text: str) -> str:
    return " ".join(text.split()).lower()


def mentions(text: str, name: str) -> bool:
    """Whether the name appears as whole words.

    So "Java" isn't found in "JavaScript", nor "C" in "C++" or "C#".
    """
    name = plain(name)
    pattern = rf"(?<![\w+#]){re.escape(name)}(?![\w+#])"
    return bool(name) and re.search(pattern, plain(text)) is not None
