import zipfile
from io import BytesIO

import pytest
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn

from app.ingestion.errors import PermanentError
from app.ingestion.parse import word
from app.ingestion.parse.blocks import Link


def xml(fragment: str):
    """A Word XML element. The fragment's outer tag gets the namespaces."""
    head, rest = fragment.split(">", 1)
    closing = "/" if head.endswith("/") else ""
    return parse_xml(f"{head.removesuffix('/')} {nsdecls('w', 'r')}{closing}>{rest}")


def run(text: str) -> str:
    return f'<w:r><w:t xml:space="preserve">{text}</w:t></w:r>'


def link_id(part, url: str) -> str:
    return part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)


def add_paragraph_xml(document, inner: str) -> None:
    paragraph = document.add_paragraph()._p
    for element in xml(f"<w:p>{inner}</w:p>"):
        paragraph.append(element)


def parse(document) -> list:
    buffer = BytesIO()
    document.save(buffer)
    return word.parse_docx(buffer.getvalue())


def summary(blocks) -> list:
    return [(b.kind, b.level, b.text) for b in blocks]


def test_a_sample_resume_gives_the_expected_blocks():
    document = Document()
    header = document.sections[0].header
    header.is_linked_to_previous = False
    header.paragraphs[0].text = "github.com/maya"
    document.add_heading("Maya Example", 0)  # the "Title" style
    document.add_heading("Experience", 1)
    document.add_paragraph("Engineer at Example Co")
    document.add_paragraph("Built a queue", style="List Bullet")
    document.add_paragraph("Used by three teams", style="List Bullet 2")
    document.add_heading("Skills", 2)
    table = document.add_table(rows=2, cols=2)
    for row, values in zip(table.rows, [("Skill", "Years"), ("Python", "5")]):
        for cell, value in zip(row.cells, values):
            cell.text = value
    document.add_paragraph("The end.")

    blocks = parse(document)

    assert summary(blocks) == [
        ("paragraph", 0, "github.com/maya"),
        ("heading", 1, "Maya Example"),
        ("heading", 1, "Experience"),
        ("paragraph", 0, "Engineer at Example Co"),
        ("list_item", 1, "Built a queue"),
        ("list_item", 2, "Used by three teams"),
        ("heading", 2, "Skills"),
        ("table", 0, "Skill | Years\nPython | 5"),
        ("paragraph", 0, "The end."),
    ]
    assert blocks[0].links == (Link("github.com/maya", "https://github.com/maya"),)


def test_both_kinds_of_word_hyperlink_are_kept():
    document = Document()
    target = link_id(document.part, "https://example.com/demo")
    add_paragraph_xml(
        document,
        run("See the ") + f'<w:hyperlink r:id="{target}">{run("demo")}</w:hyperlink>',
    )
    add_paragraph_xml(
        document,
        '<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
        '<w:r><w:instrText> HYPERLINK "https://example.com/field" </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
        + run("my talk")
        + '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
        + run(" from 2024"),
    )
    mail = link_id(document.part, "mailto:maya@example.com")
    add_paragraph_xml(document, f'<w:hyperlink r:id="{mail}">{run("Email me")}</w:hyperlink>')

    first, second, third = parse(document)

    assert (first.text, first.links) == (
        "See the demo",
        (Link("demo", "https://example.com/demo"),),
    )
    assert (second.text, second.links) == (
        "my talk from 2024",
        (Link("my talk", "https://example.com/field"),),
    )
    assert (third.text, third.links) == ("Email me", ())


def test_removed_and_hidden_text_is_left_out():
    document = Document()
    add_paragraph_xml(
        document,
        run("Kept. ")
        + '<w:del w:id="1"><w:r><w:delText>Deleted salary.</w:delText></w:r></w:del>'
        + f'<w:moveFrom w:id="2">{run("Moved away.")}</w:moveFrom>'
        + "<w:r><w:rPr><w:vanish/></w:rPr><w:t>Hidden note.</w:t></w:r>"
        + f'<w:ins w:id="3">{run("Added.")}</w:ins>',
    )

    assert summary(parse(document)) == [("paragraph", 0, "Kept. Added.")]


def test_content_controls_and_text_boxes_are_read():
    document = Document()
    body = document.element.body
    body.insert(0, xml(f"<w:sdt><w:sdtContent><w:p>{run('In a control')}</w:p></w:sdtContent></w:sdt>"))
    box = f"<w:txbxContent><w:p>{run('In a text box')}</w:p></w:txbxContent>"
    add_paragraph_xml(document, run("Around the box") + f"<w:r><w:pict>{box}</w:pict></w:r>")

    assert [b.text for b in parse(document)] == ["In a control", "Around the box", "In a text box"]


def test_a_layout_table_is_read_as_normal_content():
    document = Document()
    left, right = document.add_table(rows=1, cols=2).rows[0].cells
    left.paragraphs[0].text = "CONTACT"
    left.add_paragraph("www.maya.example.com")
    right.paragraphs[0].text = "Built a queue"
    right.paragraphs[0].style = "List Bullet"

    assert summary(parse(document)) == [
        ("heading", 1, "CONTACT"),
        ("paragraph", 0, "www.maya.example.com"),
        ("list_item", 1, "Built a queue"),
    ]


def test_capitals_are_not_guessed_as_headings_when_heading_styles_are_used():
    document = Document()
    document.add_heading("Skills", 1)
    document.add_paragraph("AWS")

    assert summary(parse(document))[1] == ("paragraph", 0, "AWS")


def test_code_styled_lines_are_joined():
    document = Document()
    document.styles.add_style("Source Code", 1)
    for line in ("def f():", "", "\treturn 1"):
        document.add_paragraph(line, style="Source Code")
    document.add_paragraph("")  # a gap: the next line starts a new block
    document.add_paragraph("f()", style="Source Code")

    assert summary(parse(document)) == [
        ("code", 0, "def f():\n\n\treturn 1"),
        ("code", 0, "f()"),
    ]


def test_a_damaged_document_fails_permanently():
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "not xml")

    for data in (buffer.getvalue(), b"not a zip"):
        with pytest.raises(PermanentError, match="couldn't be read"):
            word.parse_docx(data)


@pytest.mark.parametrize("name, size", [("word/document.xml", 2000), ("word/media/a.png", 6000)])
def test_a_document_that_unpacks_too_large_is_refused(monkeypatch, name, size):
    monkeypatch.setattr(word, "MAX_XML_BYTES", 1000)
    monkeypatch.setattr(word, "MAX_UNPACKED_BYTES", 5000)
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, "a" * size)

    with pytest.raises(PermanentError, match="too large"):
        word.parse_docx(buffer.getvalue())
