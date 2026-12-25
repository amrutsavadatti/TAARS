"""Split a document into chunks for search. No model is involved.

Headings decide where to split. The document type decides what stays together:

- resume: one job, project or education entry
- project and article: one top-level section, split further only if too long
- notes and other: paragraphs grouped up to the size limit

A chunk never crosses a top-level section. To see how a file is split:

    uv run python -m app.ingestion.chunk path/to/file resume
"""

import re
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

from app.ingestion.parse import parse_file
from app.ingestion.parse.blocks import Block, Link, as_text
from app.ingestion.parse.pdf import SECTION_NAMES

# About 500 tokens, at roughly 4 characters each. An exact count isn't needed.
MAX_CHARS = 2000
# Anything shorter says too little alone, and is merged with a neighbor.
TINY_CHARS = 200
# How much of one piece is repeated at the start of the next, when text is split.
OVERLAP_CHARS = 200

LABELS = {"resume": "Resume", "project": "Project", "article": "Article", "notes": "Notes"}
YEAR = re.compile(r"\b(19|20)\d\d\b")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    context: str  # where it comes from, such as "Project: TAARS > Architecture"
    text: str
    first_block: int  # positions in the parsed blocks, so the source can be found
    last_block: int
    page: int | None  # where it starts, for formats that have pages
    links: tuple[Link, ...]

    @property
    def embedding_text(self) -> str:
        return f"{self.context}\n{self.text}"


@dataclass
class _Section:
    heading: int | None = None  # block position of its heading
    level: int = 0
    own: list[int] = field(default_factory=list)  # blocks before any subheading
    children: list["_Section"] = field(default_factory=list)


@dataclass(frozen=True)
class _Part:
    """A block, or a part of one that was too long."""

    block: int
    text: str
    links: tuple[Link, ...] = ()
    continues: bool = False  # the rest of a paragraph that was split


@dataclass
class _Draft:
    path: tuple[str, ...]  # the headings above it
    parts: list[_Part]
    is_intro: bool = False  # text between a heading and its first subheading

    @property
    def size(self) -> int:
        return _size(self.parts)


def _size(parts: list[_Part]) -> int:
    return sum(len(part.text) + 1 for part in parts)


def _part(blocks: list[Block], index: int) -> _Part:
    return _Part(index, as_text(blocks[index]), blocks[index].links)


def _mark_resume_sections(blocks: list[Block]) -> list[Block]:
    """Make Experience, Skills and the like headings, all at the same level.

    Many resumes don't use heading styles, so a section title arrives as a
    paragraph. Others style their titles differently, which would nest one
    section inside another.
    """
    known = [
        i
        for i, block in enumerate(blocks)
        if block.kind in ("heading", "paragraph")
        and block.text.strip(" :").lower() in SECTION_NAMES
    ]
    # Level 2 if none is styled as a heading, which leaves level 1 for a name.
    level = min((blocks[i].level for i in known if blocks[i].level), default=2)
    return [
        replace(block, kind="heading", level=level) if i in known else block
        for i, block in enumerate(blocks)
    ]


def _build_tree(blocks: list[Block]) -> _Section:
    root = _Section()
    open_sections = [root]
    for index, block in enumerate(blocks):
        if block.kind != "heading":
            open_sections[-1].own.append(index)
            continue
        while len(open_sections) > 1 and open_sections[-1].level >= block.level:
            open_sections.pop()
        section = _Section(heading=index, level=block.level)
        open_sections[-1].children.append(section)
        open_sections.append(section)
    return root


def _split_text(text: str, block: Block) -> list[str]:
    """Cut a long block at the most natural places that make the pieces fit."""
    if len(text) <= MAX_CHARS:
        return [text]
    if block.kind in ("table", "code"):
        units = text.split("\n")
    else:
        units = SENTENCE_END.split(text)
    if len(units) == 1:
        units = text.split()
    if len(units) == 1:  # one enormous word
        return [text[i : i + MAX_CHARS] for i in range(0, len(text), MAX_CHARS)]
    return [piece for unit in units for piece in _split_text(unit, block)]


def _split_block(blocks: list[Block], index: int) -> list[_Part]:
    block = blocks[index]
    texts = _split_text(as_text(block), block)
    links: list[list[Link]] = [[] for _ in texts]
    for link in block.links:
        # Each link goes with the piece that shows it.
        at = next((i for i, text in enumerate(texts) if link.text in text), 0)
        links[at].append(link)
    prose = block.kind not in ("table", "code")  # those are split between lines
    return [
        _Part(index, text, tuple(found), continues=prose and i > 0)
        for i, (text, found) in enumerate(zip(texts, links))
    ]


def _overlap(piece: list[_Part]) -> list[_Part]:
    """The last sentence or short block, to repeat at the start of the next piece."""
    last = piece[-1]
    sentence = SENTENCE_END.split(last.text)[-1]
    return [_Part(last.block, sentence)] if len(sentence) <= OVERLAP_CHARS else []


def _pack(blocks: list[Block], indexes: list[int]) -> list[list[_Part]]:
    """Fill pieces up to the size limit, in order."""
    pieces: list[list[_Part]] = []
    current: list[_Part] = []
    for part in (part for i in indexes for part in _split_block(blocks, i)):
        if current and _size(current + [part]) > MAX_CHARS:
            pieces.append(current)
            current = _overlap(current)
            if _size(current + [part]) > MAX_CHARS:
                current = []
        current.append(part)
    if current:
        pieces.append(current)
    return pieces


def _resume_entries(blocks: list[Block], indexes: list[int]) -> list[list[int]]:
    """Separate jobs or degrees that have no headings of their own.

    A new entry starts at a paragraph that follows bullet points, or at a second
    short line with a year in it.
    """
    entries: list[list[int]] = []
    has_bullet = has_dated_line = False
    for index in indexes:
        block = blocks[index]
        dated = block.kind == "paragraph" and len(block.text) <= 120 and bool(YEAR.search(block.text))
        starts_entry = block.kind == "paragraph" and (
            # Lower case means a bullet that wrapped onto a new line.
            (has_bullet and not block.text[:1].islower()) or (dated and has_dated_line)
        )
        if not entries or starts_entry:
            entries.append([])
            has_bullet = has_dated_line = False
        entries[-1].append(index)
        has_bullet = has_bullet or block.kind == "list_item"
        has_dated_line = has_dated_line or dated
    return entries


def _subtree(section: _Section) -> list[int]:
    """Every block under a section's heading, in order."""
    indexes = list(section.own)
    for child in section.children:
        indexes += [child.heading, *_subtree(child)]
    return indexes


def _with_links(draft: _Draft, blocks: list[Block], heading: int) -> None:
    """A heading is only in the context, so keep its links on the chunk."""
    if blocks[heading].links:
        draft.parts[0:0] = [_Part(heading, "", blocks[heading].links)]


def _draft_section(
    blocks: list[Block], section: _Section, path: tuple[str, ...], document_type: str
) -> list[_Draft]:
    path = (*path, blocks[section.heading].text)
    resume = document_type == "resume"
    below = _subtree(section)

    whole_fits = _size([_part(blocks, i) for i in below]) <= MAX_CHARS
    if not below:  # a heading with nothing under it is still content
        return [_Draft(path, [_part(blocks, section.heading)])]
    if whole_fits and not resume and document_type in ("project", "article"):
        drafts = [_Draft(path, [_part(blocks, i) for i in below])]
    else:
        groups = _resume_entries(blocks, section.own) if resume else [section.own]
        drafts = [
            _Draft(path, piece, is_intro=bool(section.children))
            for group in groups
            for piece in _pack(blocks, group)
        ]
        for child in section.children:
            drafts += _draft_section(blocks, child, path, document_type)
    _with_links(drafts[0], blocks, section.heading)
    return drafts


def _join(first: _Draft, second: _Draft) -> _Draft:
    """One draft from two. Headings they don't share move into the text."""
    shared = 0
    while (
        shared < min(len(first.path), len(second.path))
        and first.path[shared] == second.path[shared]
    ):
        shared += 1
    parts = []
    for draft in (first, second):
        if extra := draft.path[shared:]:
            parts.append(_Part(draft.parts[0].block, " > ".join(extra)))
        parts += draft.parts
    return _Draft(first.path[:shared], parts)


def _merge_tiny(drafts: list[_Draft], document_type: str) -> list[_Draft]:
    """Merge fragments within one top-level section.

    Resume entries stay separate however short, so only an introduction is merged.
    """
    merged: list[_Draft] = []
    for draft in drafts:
        if merged:
            previous = merged[-1]
            if document_type == "resume":
                tiny = previous.is_intro and previous.size < TINY_CHARS
            else:
                tiny = min(previous.size, draft.size) < TINY_CHARS
            if tiny and previous.size + draft.size <= MAX_CHARS:
                merged[-1] = _join(previous, draft)
                continue
        merged.append(draft)
    return merged


def _chunk(blocks: list[Block], draft: _Draft, name: str) -> Chunk:
    text = ""
    for part in draft.parts:
        if not part.text:
            continue
        if text:
            text += " " if part.continues else "\n"
        text += part.text
    links = {link.url: link for part in draft.parts for link in part.links}
    indexes = [part.block for part in draft.parts]
    return Chunk(
        context=" > ".join([name, *draft.path]),
        text=text,
        first_block=min(indexes),
        last_block=max(indexes),
        page=blocks[min(indexes)].page,
        links=tuple(links.values()),
    )


def chunk_document(blocks: list[Block], document_type: str, filename: str) -> list[Chunk]:
    if document_type == "resume":
        blocks = _mark_resume_sections(blocks)
    root = _build_tree(blocks)
    title, title_heading = Path(filename).stem, None
    # A single heading above everything else is the document's title, not a section.
    if not root.own and len(root.children) == 1:
        root = root.children[0]
        title, title_heading = blocks[root.heading].text, root.heading

    top_sections = []
    if document_type == "resume":
        intro = _resume_entries(blocks, root.own)
    else:
        intro = [root.own]
    drafts = [_Draft((), piece) for group in intro for piece in _pack(blocks, group)]
    if drafts:
        top_sections.append(drafts)
    for child in root.children:
        top_sections.append(_draft_section(blocks, child, (), document_type))

    drafts = [d for section in top_sections for d in _merge_tiny(section, document_type)]
    if title_heading is not None:
        if drafts:
            _with_links(drafts[0], blocks, title_heading)
        else:  # the document is only a title
            drafts = [_Draft((), [_part(blocks, title_heading)])]

    name = f"{LABELS.get(document_type, 'Document')}: {title}"
    return [_chunk(blocks, draft, name) for draft in drafts]


if __name__ == "__main__":
    path = Path(sys.argv[1])
    found = chunk_document(parse_file(path.name, path.read_bytes()), sys.argv[2], path.name)
    for chunk in found:
        print(f"--- {chunk.context}\n{chunk.text}")
