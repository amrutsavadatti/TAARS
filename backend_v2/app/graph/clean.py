"""Make the answer safe to show, a piece at a time.

Only citations of real sources and links the owner approved get through. Text
already sent can't be taken back, so each piece is held until no address or
citation in it can still be incomplete.
"""

import re

from app.ingestion.parse.urls import URL, trim, web_url

# Text held back for an open bracket. A stray "[" must not stall the answer.
MAX_HELD = 300

MARKDOWN_LINK = re.compile(r"!?\[([^\[\]]*)\]\(([^)]*)\)")
CITATION = re.compile(r"[ \t]*\[\s*(S\d+(?:\s*[,;]\s*S?\d+)*)\s*\]", re.IGNORECASE)
# What document parsing looks for, and also addresses only an answer should
# worry about: other schemes, "//host", and a bare lowercase domain.
ADDRESS = re.compile(
    r"(?:(?<![\w])(?i:mailto|javascript|data|ftp|file|tel):(?=\S)[^\s<>\"'`]+"
    r"|(?<![\w:/])//[\w-]+\.[^\s<>\"'`]+"
    rf"|{URL.pattern}"
    r"|(?<![\w@./-])(?:[a-z0-9-]+\.)+(?:com|org|net|dev|me)(?![\w-]|\.\w))"
)


def _key(address: str) -> str:
    """So that "github.com/maya" matches the stored "https://github.com/maya/"."""
    return (web_url(address) or address).rstrip("/")


class Cleaner:
    def __init__(self, labels: set[str], urls: set[str]) -> None:
        self.labels = labels  # such as {"S1", "S2"}
        self.urls = {_key(url) for url in urls}
        self.held = ""

    def feed(self, piece: str) -> str:
        """Add a piece, and get back whatever is now safe to send."""
        self.held += piece
        # Cut before the last gap: an address never has a space in it, and the
        # space goes with whatever follows, in case that is removed.
        cut = 0
        for gap in re.finditer(r"\s+", self.held):
            if not self._open(self.held[: gap.start()]):
                cut = gap.start()
        ready, self.held = self.held[:cut], self.held[cut:]
        return self._clean(ready)

    def flush(self) -> str:
        ready, self.held = self.held, ""
        return self._clean(ready)

    @staticmethod
    def _open(text: str) -> bool:
        """Whether a citation or a Markdown link may still be unfinished."""
        tail = text[-MAX_HELD:]
        return tail.rfind("[") > tail.rfind("]") or tail.rfind("](") > tail.rfind(")")

    def _clean(self, text: str) -> str:
        text = MARKDOWN_LINK.sub(self._markdown_link, text)
        text = CITATION.sub(self._citation, text)
        return re.sub(rf"([ \t]*)({ADDRESS.pattern})", self._address, text)

    def _markdown_link(self, match: re.Match) -> str:
        label, target = match[1], match[2].strip()
        if _key(target) not in self.urls:
            return label
        # A label that is itself an address could show one place and open another.
        return target if re.search(ADDRESS.pattern, label) else match[0]

    def _citation(self, match: re.Match) -> str:
        space = match[0][: match[0].index("[")]
        cited = [f"S{number}" for number in re.findall(r"\d+", match[1])]
        real = "".join(f"[{label}]" for label in cited if label in self.labels)
        return space + real if real else ""

    def _address(self, match: re.Match) -> str:
        space, found = match[1], match[2]
        address = trim(found)
        rest = found[len(address) :]  # punctuation that belongs to the sentence
        return match[0] if _key(address) in self.urls else (rest or "")
