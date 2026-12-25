"""Plain text. It has no markup, so structure comes from blank lines and layout."""

import re

from app.ingestion.parse.blocks import Block
from app.ingestion.parse.urls import find_links

LIST_ITEM = re.compile(r"(?P<indent>[ \t]*)(?:[-*•‣◦]|\d{1,3}[.)])[ \t]+(?P<text>\S.*)")
MAX_HEADING_LENGTH = 60


def parse_text(data: bytes) -> list[Block]:
    blocks: list[Block] = []
    lines: list[str] = []  # the block being collected
    kind, level = "paragraph", 0

    def finish() -> None:
        nonlocal kind, level
        if lines:
            text = "\n".join(lines)
            blocks.append(Block(kind, text, level, tuple(find_links(text))))
            lines.clear()
        kind, level = "paragraph", 0

    previous_blank = True
    for line in data.decode("utf-8-sig").splitlines():
        stripped = line.strip()
        if not stripped:
            finish()
        elif item := LIST_ITEM.fullmatch(line.rstrip()):
            finish()
            kind = "list_item"
            level = 1 + len(item["indent"].expandtabs(4)) // 2
            lines.append(item["text"])
        elif previous_blank and _is_heading(stripped):
            finish()
            blocks.append(Block("heading", stripped, level=1))
        else:
            if kind == "list_item" and not line[0].isspace():
                finish()  # only indented lines continue a list item
            lines.append(stripped)
        previous_blank = not stripped
    finish()
    return blocks


def _is_heading(line: str) -> bool:
    # A short line in capitals on its own, such as EXPERIENCE.
    return line.isupper() and len(line) <= MAX_HEADING_LENGTH and not line.endswith((".", ",", ";"))
