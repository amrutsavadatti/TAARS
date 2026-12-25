"""The format every parser produces: a document as a list of blocks, in order."""

from dataclasses import dataclass
from typing import Literal

BlockKind = Literal["heading", "paragraph", "list_item", "code", "table"]


@dataclass(frozen=True)
class Link:
    text: str  # what the reader saw, which may be the URL itself
    url: str  # always http or https


@dataclass(frozen=True)
class Block:
    kind: BlockKind
    text: str
    level: int = 0  # heading: 1 to 6. list_item: nesting depth from 1.
    links: tuple[Link, ...] = ()
    page: int | None = None  # for formats that have pages


def as_text(block: Block) -> str:
    """One block as plain text, keeping headings and lists recognizable."""
    if block.kind == "heading":
        return f"{'#' * block.level} {block.text}"
    if block.kind == "list_item":
        return f"- {block.text}"
    return block.text
