"""Word documents (.docx).

The XML is walked directly. python-docx's paragraph and table helpers skip
content controls and text boxes, which resume templates often use.

Left out on purpose, so it can't be published: tracked deletions, hidden text,
comments and footnotes.
"""

import re
import zipfile
from io import BytesIO

from docx import Document
from docx.oxml.ns import qn

from app.ingestion.errors import PermanentError
from app.ingestion.parse.blocks import Block, Link
from app.ingestion.parse.text import is_heading
from app.ingestion.parse.urls import find_links, web_url

# A .docx is a zip archive, so a small upload can unpack to something huge.
MAX_UNPACKED_BYTES = 100 * 1024 * 1024
MAX_XML_BYTES = 20 * 1024 * 1024

MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
A_HYPERLINK = "{http://schemas.openxmlformats.org/drawingml/2006/main}hlinkClick"
# Formatting settings, removed text, and the duplicate copy of a text box.
SKIPPED = {qn("w:pPr"), qn("w:rPr"), qn("w:del"), qn("w:moveFrom"), f"{MC}Fallback"}
CHARACTERS = {qn("w:tab"): "\t", qn("w:br"): "\n", qn("w:cr"): "\n", qn("w:noBreakHyphen"): "-"}
FIELD_HYPERLINK = re.compile(r'\s*HYPERLINK\s+"([^"]+)"')


def parse_docx(data: bytes) -> list[Block]:
    _check_unpacked_size(data)
    try:
        document = Document(BytesIO(data))
        return _Reader(document).read()
    except Exception as error:
        raise PermanentError(
            "This Word document couldn't be read. It may be damaged."
        ) from error


def _check_unpacked_size(data: bytes) -> None:
    # The sizes listed in the archive can be trusted as a ceiling: zipfile never
    # returns more than the listed size for an entry.
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
    except zipfile.BadZipFile as error:
        raise PermanentError("This Word document couldn't be read. It may be damaged.") from error
    total = sum(entry.file_size for entry in entries)
    xml = sum(e.file_size for e in entries if e.filename.endswith((".xml", ".rels")))
    if total > MAX_UNPACKED_BYTES or xml > MAX_XML_BYTES:
        raise PermanentError("This Word document is too large once unpacked.")


class _Paragraph:
    """The text and links of one paragraph, collected from its XML."""

    def __init__(self, element, part) -> None:
        self.part = part  # resolves link IDs
        self.text = ""
        self.links: list[Link] = []
        self.text_boxes: list = []
        self._plain = ""  # text outside links, searched for bare URLs
        self._fields: list[dict] = []  # Word's other way of writing a link
        self._in_link = 0
        self._walk(element)
        self._search_plain()
        self.raw = self.text.rstrip()  # keeps indentation, for code
        self.text = self.text.replace("\t", " ").strip()

    def _walk(self, element) -> None:
        for child in element:
            tag = child.tag
            if tag in SKIPPED or (tag == qn("w:r") and _is_hidden(child)):
                continue
            if tag == qn("w:t"):
                self._add(child.text or "")
            elif tag in CHARACTERS:
                self._add(CHARACTERS[tag])
            elif tag == qn("w:txbxContent"):
                self.text_boxes.append(child)  # its paragraphs become their own blocks
            elif tag == qn("w:hyperlink"):
                self._link(child, self._target(child.get(qn("r:id"))))
            elif tag == qn("w:fldSimple"):
                self._link(child, _field_url(child.get(qn("w:instr"), "")))
            elif tag == qn("w:instrText"):
                if self._fields:
                    self._fields[-1]["instruction"] += child.text or ""
            elif tag == qn("w:fldChar"):
                self._field_mark(child.get(qn("w:fldCharType")))
            else:
                if tag == A_HYPERLINK:  # a link on a picture or icon
                    self._add_link("", self._target(child.get(qn("r:id"))))
                self._walk(child)

    def _add(self, text: str) -> None:
        self.text += text
        if not self._in_link:
            self._plain += text

    def _search_plain(self) -> None:
        self.links.extend(find_links(self._plain))
        self._plain = ""

    def _link(self, element, address: str) -> None:
        self._search_plain()
        start = len(self.text)
        self._in_link += 1
        self._walk(element)
        self._in_link -= 1
        self._add_link(self.text[start:], address)

    def _field_mark(self, mark: str) -> None:
        # A field is: begin, instruction, separate, visible text, end.
        if mark == "begin":
            self._fields.append({"instruction": "", "url": "", "start": 0})
        elif mark == "separate" and self._fields:
            field = self._fields[-1]
            field["url"] = _field_url(field["instruction"])
            if field["url"]:
                self._search_plain()
                field["start"] = len(self.text)
                self._in_link += 1
        elif mark == "end" and self._fields:
            field = self._fields.pop()
            if field["url"]:
                self._in_link -= 1
                self._add_link(self.text[field["start"] :], field["url"])

    def _target(self, relationship_id: str | None) -> str:
        relationship = self.part.rels.get(relationship_id)
        return relationship.target_ref if relationship and relationship.is_external else ""

    def _add_link(self, text: str, address: str) -> None:
        if url := web_url(address):
            self.links.append(Link(text.strip() or url, url))


def _is_hidden(run) -> bool:
    mark = run.find(f"{qn('w:rPr')}/{qn('w:vanish')}")
    return mark is not None and mark.get(qn("w:val")) not in ("0", "false")


def _field_url(instruction: str) -> str:
    match = FIELD_HYPERLINK.match(instruction)
    return match[1] if match else ""


class _Reader:
    def __init__(self, document) -> None:
        self.document = document
        self.styles = {style.style_id: style for style in document.styles}
        self.blocks: list[Block] = []
        self.in_code = False  # the previous paragraph was a line of code
        body = document.element.body
        # If the author used heading styles, don't also guess headings from capitals.
        self.has_headings = any(
            self._heading_level(p) for p in body.iter(qn("w:p"))
        )

    def read(self) -> list[Block]:
        # Headers often hold a resume's contact details and links.
        seen = set()
        for section in self.document.sections:
            for header in (section.first_page_header, section.header):
                if not header.is_linked_to_previous:
                    first = len(self.blocks)
                    self._read_container(header._element, header.part)
                    new = [b for b in self.blocks[first:] if b not in seen]
                    seen.update(new)
                    self.blocks[first:] = new  # the same header is often repeated
        self._read_container(self.document.element.body, self.document.part)
        return self.blocks

    def _read_container(self, container, part) -> None:
        for child in container:
            if child.tag == qn("w:p"):
                self._read_paragraph(child, part)
            elif child.tag == qn("w:tbl"):
                self._read_table(child, part)
            elif child.tag in (qn("w:sdt"), qn("w:sdtContent"), qn("w:customXml")):
                self._read_container(child, part)  # wrappers, such as content controls

    def _read_paragraph(self, element, part) -> None:
        paragraph = _Paragraph(element, part)
        name = self._style_name(element)
        if "code" in name or name in ("html preformatted", "macro text"):
            self._add_code(paragraph.raw)
        else:
            self.in_code = False
            self._add_text(element, paragraph, name)
        for text_box in paragraph.text_boxes:
            self._read_container(text_box, part)

    def _add_text(self, element, paragraph: _Paragraph, style_name: str) -> None:
        text, links = paragraph.text, tuple(paragraph.links)
        if not (text or links) or style_name.startswith("toc"):  # skip tables of contents
            return
        list_level = self._list_level(element)
        if level := self._heading_level(element):
            self.blocks.append(Block("heading", text, level, links))
        elif list_level:
            self.blocks.append(Block("list_item", text, list_level, links))
        elif not self.has_headings and is_heading(text):
            self.blocks.append(Block("heading", text, 1, links))
        else:
            self.blocks.append(Block("paragraph", text, links=links))

    def _add_code(self, line: str) -> None:
        # Word has one paragraph per line of code. Join them into one block.
        if self.in_code:
            line = f"{self.blocks.pop().text}\n{line}"
        elif not line:
            return
        self.blocks.append(Block("code", line))
        self.in_code = True

    def _read_table(self, table, part) -> None:
        self.in_code = False
        rows = [row.findall(qn("w:tc")) for row in table.iter(qn("w:tr"))]
        cells = [cell for row in rows for cell in row]
        if any(self._is_layout_cell(cell, part) for cell in cells):
            # A table used to arrange the page: read its cells as normal content.
            for cell in cells:
                self._read_container(cell, part)
            return

        lines, links = [], []
        for row in rows:
            values = []
            for cell in row:
                paragraphs = [_Paragraph(p, part) for p in cell.iter(qn("w:p"))]
                values.append(" ".join(p.text for p in paragraphs if p.text))
                links += [link for p in paragraphs for link in p.links]
            if any(values):
                lines.append(" | ".join(values))
        if lines:
            self.blocks.append(Block("table", "\n".join(lines), links=tuple(links)))

    def _is_layout_cell(self, cell, part) -> bool:
        paragraphs = [p for p in cell.iter(qn("w:p")) if _Paragraph(p, part).text]
        return len(paragraphs) > 1 or any(
            self._heading_level(p) or self._list_level(p) for p in paragraphs
        )

    def _style_chain(self, element):
        """The paragraph's style, then the styles it is based on."""
        reference = element.find(f"{qn('w:pPr')}/{qn('w:pStyle')}")
        style = self.styles.get(reference.get(qn("w:val"))) if reference is not None else None
        seen = set()
        while style is not None and style.style_id not in seen:
            seen.add(style.style_id)
            yield style
            style = style.base_style

    def _style_name(self, element) -> str:
        style = next(self._style_chain(element), None)
        return (style.name or "").lower() if style else ""

    def _heading_level(self, element) -> int:
        """1 to 6 for a heading, 0 for anything else."""
        for style in self._style_chain(element):
            name = (style.name or "").lower()
            if name == "title":
                return 1
            if match := re.fullmatch(r"heading (\d)", name):
                return min(int(match[1]), 6)
        return 0

    def _list_level(self, element) -> int:
        """Nesting depth from 1 for a list item, 0 for anything else."""
        own = [element.find(qn("w:pPr"))]
        inherited = [style.element.find(qn("w:pPr")) for style in self._style_chain(element)]
        for properties in own + inherited:
            numbering = properties.find(qn("w:numPr")) if properties is not None else None
            if numbering is None:
                continue
            number = numbering.find(qn("w:numId"))
            if number is not None and number.get(qn("w:val")) == "0":
                return 0  # numbering switched off
            level = numbering.find(qn("w:ilvl"))
            if level is not None:
                return int(level.get(qn("w:val"))) + 1
            # Built-in styles such as "List Bullet 2" carry the depth in the name.
            suffix = re.search(r" (\d)$", self._style_name(element))
            return int(suffix[1]) if suffix else 1
        return 0
