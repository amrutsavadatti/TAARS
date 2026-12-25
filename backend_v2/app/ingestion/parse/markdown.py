"""Markdown, including the HTML that often appears in README files."""

from html.parser import HTMLParser

from markdown_it import MarkdownIt
from markdown_it.token import Token

from app.ingestion.parse.blocks import Block, Link
from app.ingestion.parse.urls import find_links, web_url

PARSER = MarkdownIt("commonmark").enable("table")


def parse_markdown(data: bytes) -> list[Block]:
    blocks: list[Block] = []
    list_depth = 0
    heading_level = 0
    rows: list[list[str]] | None = None  # set while inside a table
    table_links: list[Link] = []

    for token in PARSER.parse(data.decode("utf-8-sig")):
        match token.type:
            case "bullet_list_open" | "ordered_list_open":
                list_depth += 1
            case "bullet_list_close" | "ordered_list_close":
                list_depth -= 1
            case "heading_open":
                heading_level = int(token.tag[1])  # "h2" -> 2
            case "heading_close":
                heading_level = 0
            case "table_open":
                rows, table_links = [], []
            case "tr_open":
                rows.append([])
            case "table_close":
                text = "\n".join(" | ".join(row) for row in rows)
                blocks.append(Block("table", text, links=tuple(table_links)))
                rows = None
            case "fence" | "code_block":
                blocks.append(Block("code", token.content.rstrip("\n")))
            case "html_block":
                text, links = _read_html(token.content)
                found = {link.url for link in links}
                links += tuple(link for link in find_links(text) if link.url not in found)
                if text or links:
                    blocks.append(Block("paragraph", text, links=links))
            case "inline":
                text, links = _read_inline(token.children or [])
                if rows is not None:
                    rows[-1].append(text)
                    table_links.extend(links)
                elif not (text or links):
                    continue
                elif heading_level:
                    blocks.append(Block("heading", text, heading_level, links))
                elif list_depth:
                    blocks.append(Block("list_item", text, list_depth, links))
                else:
                    blocks.append(Block("paragraph", text, links=links))
    return blocks


def _read_inline(tokens: list[Token]) -> tuple[str, tuple[Link, ...]]:
    """The text without formatting marks, and the links in it."""
    text = ""
    links: list[Link] = []
    plain = ""  # text since the last link or code span, searched for bare URLs
    link_start, href = 0, None

    def search_plain() -> None:
        nonlocal plain
        if href is None:
            links.extend(find_links(plain))
        plain = ""

    for token in tokens:
        match token.type:
            case "link_open":
                search_plain()
                link_start, href = len(text), token.attrGet("href")
            case "link_close":
                if url := web_url(href or ""):
                    links.append(Link(text[link_start:] or url, url))
                plain, href = "", None
            case "text":
                text += token.content
                plain += token.content
            case "code_inline":
                search_plain()
                text += token.content
            case "image":
                text += token.content  # the alt text
            case "softbreak" | "hardbreak":
                search_plain()
                text += " " if token.type == "softbreak" else "\n"
            case "html_inline":
                search_plain()
                links.extend(_read_html(token.content)[1])
    search_plain()
    return text.strip(), tuple(links)


class _HTMLReader(HTMLParser):
    """Collects visible text and link targets. Comments are dropped."""

    def __init__(self) -> None:
        super().__init__()
        self.words: list[str] = []
        self.links: list[Link] = []
        self.hidden = 0
        self.href: str | None = None
        self.link_words: list[str] = []

    def handle_starttag(self, tag, attrs) -> None:
        if tag in ("script", "style"):
            self.hidden += 1
        elif tag == "a":
            self.href, self.link_words = dict(attrs).get("href"), []

    def handle_endtag(self, tag) -> None:
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)
        elif tag == "a":
            self.close_link()

    def handle_data(self, data) -> None:
        if not self.hidden:
            self.words += data.split()
            self.link_words += data.split()

    def close_link(self) -> None:
        if url := web_url(self.href or ""):
            self.links.append(Link(" ".join(self.link_words) or url, url))
        self.href = None


def _read_html(html: str) -> tuple[str, tuple[Link, ...]]:
    reader = _HTMLReader()
    reader.feed(html)
    reader.close()
    reader.close_link()  # an <a> whose end tag is in another token
    return " ".join(reader.words), tuple(reader.links)
