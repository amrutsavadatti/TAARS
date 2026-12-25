"""PDF files.

A PDF has no paragraphs or headings, only words at positions. Structure is
inferred from font size, boldness, spacing and indentation, so it is a best
guess. Scanned pages have no words at all and are refused.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from io import BytesIO
from statistics import median

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect

from app.ingestion.errors import PermanentError
from app.ingestion.parse.blocks import Block, Link
from app.ingestion.parse.text import is_heading
from app.ingestion.parse.urls import find_links, web_url

MAX_PAGES = 100
# Fewer characters than this in the whole file means there is no real text.
MIN_TEXT_CHARS = 20

# Includes the private-use characters that Word's bullet fonts produce.
BULLET = re.compile(r"(?:[•‣◦▪●○■–*\-\uf0b7\uf0a7]|\(cid:127\)|\d{1,2}[.)])\s+(?=\S)")
UNREADABLE = re.compile(r"\(cid:\d+\)")
PAGE_NUMBER = re.compile(r"(?i)(page\s*)?\d{1,3}(\s*(of|/)\s*\d{1,3})?")
DATE = re.compile(r"(?i)\b(19|20)\d\d\b|\bpresent\b")
SECTION_NAMES = {
    "summary", "profile", "about", "experience", "work experience", "employment", "education",
    "skills", "technical skills", "projects", "publications", "certifications", "awards",
    "languages", "interests", "volunteering", "contact", "professional experience",
    "professional summary", "work history", "personal projects", "core skills", "key skills",
}


@dataclass
class _Line:
    """Words that sit side by side, in one column."""

    words: list[dict]
    page: int
    column: int = 0
    links: list[Link] = field(default_factory=list)

    def __post_init__(self) -> None:
        text = self.words[0]["text"]
        for before, word in zip(self.words, self.words[1:]):
            touching = word["x0"] - before["x1"] < 1  # one word in two fonts
            text += word["text"] if touching else f" {word['text']}"
        self.text = text
        self.x0 = self.words[0]["x0"]
        self.x1 = self.words[-1]["x1"]
        self.top = min(word["top"] for word in self.words)
        self.bottom = max(word["bottom"] for word in self.words)
        self.size = round(max(word["size"] for word in self.words) * 2) / 2
        bold = sum(len(w["text"]) for w in self.words if _is_bold(w["fontname"]))
        self.bold = bold > sum(len(w["text"]) for w in self.words) / 2


def _is_bold(font: str) -> bool:
    return any(mark in font.lower() for mark in ("bold", "black", "heavy"))


def parse_pdf(data: bytes) -> list[Block]:
    try:
        lines = _read_lines(data)
    except PermanentError:
        raise
    except Exception as error:
        cause = error.args[0] if error.args else None
        if isinstance(cause, PDFPasswordIncorrect):
            message = "This PDF is password protected. Upload a copy without a password."
        else:
            message = "This PDF couldn't be read. It may be damaged."
        raise PermanentError(message) from error

    if sum(len(line.text) for line in lines) < MIN_TEXT_CHARS:
        raise PermanentError(
            "This PDF has no text, so it is probably a scan. "
            "Upload a version with selectable text."
        )
    return _to_blocks(_drop_repeated(lines))


def _read_lines(data: bytes) -> list[_Line]:
    """Every line of the document, in reading order, with its links."""
    lines: list[_Line] = []
    with pdfplumber.open(BytesIO(data)) as pdf:
        if len(pdf.pages) > MAX_PAGES:
            raise PermanentError(f"This PDF has more than {MAX_PAGES} pages.")
        for number, page in enumerate(pdf.pages, start=1):
            # dedupe_chars: some files draw text twice to fake bold.
            words = page.dedupe_chars().extract_words(extra_attrs=["size", "fontname"])
            for word in words:
                if not BULLET.match(word["text"] + " x"):
                    word["text"] = UNREADABLE.sub("", word["text"])
            words = [w for w in words if w["text"] and 0 <= w["x0"] < page.width]
            page_lines = _in_reading_order(words, page.width, number)
            _attach_links(page_lines, page.hyperlinks)
            lines += page_lines
            page.close()  # frees the page's cached objects
    return lines


def _in_reading_order(words: list[dict], width: float, page: int) -> list[_Line]:
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["bottom"], w["x0"])):
        if rows and word["bottom"] - rows[-1][0]["bottom"] <= 3:
            rows[-1].append(word)
        else:
            rows.append([word])

    # Split each row where there is a wide gap, which may be between columns.
    split_rows: list[list[_Line]] = []
    for row in rows:
        row.sort(key=lambda w: w["x0"])
        groups = [[row[0]]]
        for before, word in zip(row, row[1:]):
            if word["x0"] - before["x1"] > max(1.5 * word["size"], 12):
                groups.append([])
            groups[-1].append(word)
        split_rows.append([_Line(group, page) for group in groups])

    gutter = _find_gutter([line for row in split_rows for line in row], width)
    if gutter is None:
        # One column. A wide gap is then something like a right-aligned date.
        return [_Line([w for line in row for w in line.words], page) for row in split_rows]

    ordered: list[_Line] = []
    left: list[_Line] = []
    right: list[_Line] = []
    for line in (line for row in split_rows for line in row):
        if line.x0 < gutter < line.x1:  # full width: finish both columns first
            ordered += left + right + [line]
            left, right = [], []
        elif line.x1 <= gutter:
            line.column = 1
            left.append(line)
        else:
            line.column = 2
            right.append(line)
    return ordered + left + right


def _find_gutter(lines: list[_Line], width: float) -> float | None:
    """The x position of the space between two columns, if the page has two."""
    candidates: list[tuple[int, int]] = []  # (lines crossing it, x)
    for x in range(int(width * 0.2), int(width * 0.8), 4):
        left = [line for line in lines if line.x1 <= x]
        right = [line for line in lines if line.x0 >= x]
        crossing = len(lines) - len(left) - len(right)
        if crossing <= 0.15 * len(lines) and _is_column(left) and _is_column(right):
            candidates.append((crossing, x))
    if not candidates:
        return None
    fewest = min(candidates)[0]
    best = [x for crossing, x in candidates if crossing == fewest]
    return best[len(best) // 2]  # the middle of the gap


def _is_column(side: list[_Line]) -> bool:
    """Whether these lines read as a column of their own.

    Dates or places set against the right margin, and "Label:" followed by its
    value, also leave a gap down the page but belong with the text beside them.
    """
    if len(side) < 4:
        return False
    ordered = sorted(side, key=_top)
    gaps = [below.top - above.bottom for above, below in zip(ordered, ordered[1:])]
    scattered = median(gaps) > 1.5 * median(line.size for line in side)
    dates = sum(1 for line in side if len(line.text) <= 30 and DATE.search(line.text))
    labels = sum(1 for line in side if line.text.endswith(":"))
    return not scattered and dates <= len(side) / 2 and labels <= len(side) / 2


def _attach_links(lines: list[_Line], hyperlinks: list[dict]) -> None:
    for hyperlink in hyperlinks:
        url = web_url(hyperlink.get("uri") or "")
        if not url or not lines:
            continue
        found = False
        for line in lines:
            words = [
                w["text"]
                for w in line.words
                if hyperlink["x0"] <= (w["x0"] + w["x1"]) / 2 <= hyperlink["x1"]
                and hyperlink["top"] <= (w["top"] + w["bottom"]) / 2 <= hyperlink["bottom"]
            ]
            if words:
                line.links.append(Link(" ".join(words), url))
                found = True
        if not found:  # a link on an icon or picture: keep it with the nearest line
            nearest = min(lines, key=lambda line: abs(line.top - hyperlink["top"]))
            nearest.links.append(Link(url, url))


def _drop_repeated(lines: list[_Line]) -> list[_Line]:
    """Remove page numbers, and all but the first copy of running headers and footers."""
    pages = lines[-1].page

    def key(line: _Line) -> str:
        return re.sub(r"\d+", "#", line.text)

    by_page: dict[int, list[_Line]] = {}
    for line in lines:
        by_page.setdefault(line.page, []).append(line)
    # Only the first and last line of each page can be a header or footer.
    edges = [e for p in by_page.values() for e in (min(p, key=_top), max(p, key=_top))]
    counts = Counter(key(line) for line in edges)
    edge_ids = {id(line) for line in edges}

    kept, seen = [], set()
    for line in lines:
        if pages > 1 and id(line) in edge_ids:
            if PAGE_NUMBER.fullmatch(line.text):
                continue
            if counts[key(line)] > pages / 2:
                if key(line) in seen:
                    continue
                seen.add(key(line))
        kept.append(line)
    return kept


def _top(line: _Line) -> float:
    return line.top


def _to_blocks(lines: list[_Line]) -> list[Block]:
    """Classify each line, and join the lines that belong to one block."""
    sizes: Counter[float] = Counter()
    for line in lines:
        sizes[line.size] += len(line.text)
    body = sizes.most_common(1)[0][0]
    heading_sizes = sorted({s for s in sizes if s >= body * 1.15}, reverse=True)

    def heading_level(line: _Line) -> int:
        if len(line.text) > 100:
            return 0
        if line.size in heading_sizes:
            return min(heading_sizes.index(line.size) + 1, 6)
        known = line.text.strip(" :").lower() in SECTION_NAMES
        # One unknown word in capitals is more likely a skill, such as AWS.
        capitals = is_heading(line.text) and (known or " " in line.text)
        if capitals or (known and line.bold):
            return min(len(heading_sizes) + 1, 6)
        return 0

    groups: list[tuple[str, int, list[_Line]]] = []
    bullet_indents = sorted({round(l.x0 / 6) for l in lines if BULLET.match(l.text)})

    for line in lines:
        bullet = BULLET.match(line.text)
        level = 0 if bullet else heading_level(line)
        if level:
            kind = "heading"
        elif bullet:
            kind, level = "list_item", bullet_indents.index(round(line.x0 / 6)) + 1
        else:
            kind = "paragraph"

        if groups and not bullet:
            open_kind, open_level, open_lines = groups[-1]
            previous = open_lines[-1]
            close = (
                (line.page, line.column) == (previous.page, previous.column)
                and line.top - previous.bottom <= 0.6 * line.size
                and line.size == previous.size
            )
            continues = close and (
                (open_kind == "heading" and kind == "heading" and level == open_level)
                # Wrapped text under a bullet is indented past the bullet.
                or (open_kind == "list_item" and kind == "paragraph" and line.x0 > open_lines[0].x0 + 1)
                or (open_kind == kind == "paragraph" and line.bold == previous.bold)
            )
            if continues:
                open_lines.append(line)
                continue
        groups.append((kind, level, [line]))

    return [_block(kind, level, group) for kind, level, group in groups]


def _block(kind: str, level: int, lines: list[_Line]) -> Block:
    text = "\n".join(line.text for line in lines)
    if kind == "list_item":
        text = BULLET.sub("", text, count=1) if BULLET.match(text) else text

    links: dict[str, str] = {}  # url -> visible text
    for link in (link for line in lines for link in line.links):
        # A link that wraps onto a second line arrives in two parts.
        links[link.url] = f"{links[link.url]} {link.text}" if link.url in links else link.text
    for link in find_links(text):
        if link.url not in links and not any(link.text in seen for seen in links.values()):
            links[link.url] = link.text

    return Block(
        kind, text, level, tuple(Link(t, url) for url, t in links.items()), page=lines[0].page
    )
