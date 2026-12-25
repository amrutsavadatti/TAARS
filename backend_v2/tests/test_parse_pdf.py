from io import BytesIO

import pytest
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.ingestion.errors import PermanentError
from app.ingestion.parse import pdf
from app.ingestion.parse.blocks import Link

WIDTH, HEIGHT = A4
NORMAL, BOLD = "Helvetica", "Helvetica-Bold"


def make_pdf(*pages, **options) -> bytes:
    """Each page is a list of (x, y from the top, text, size, font)."""
    buffer = BytesIO()
    drawing = canvas.Canvas(buffer, pagesize=A4, **options)
    for page in pages:
        for x, y, text, size, font in page:
            drawing.setFont(font, size)
            drawing.drawString(x, HEIGHT - y, text)
        drawing.showPage()
    drawing.save()
    return buffer.getvalue()


def line(y, text, size=10, font=NORMAL, x=50):
    return (x, y, text, size, font)


def summary(blocks):
    return [(b.kind, b.level, b.text) for b in blocks]


RESUME = [
    line(60, "Maya Example", 20, BOLD),
    line(80, "maya@example.com | github.com/maya"),
    line(115, "Experience", 13, BOLD),
    line(135, "Engineer, Example Co", font=BOLD),
    (480, 135, "2020 - 2024", 10, NORMAL),  # a right-aligned date
    line(150, "Worked on the platform team, which runs the services that"),
    line(162, "other teams build on."),
    line(180, "• Built a job queue used by three teams, replacing a set of", x=60),
    line(192, "scripts run by hand", x=68),
    line(204, "• Led a team of two", x=60),
    line(216, "• Hired one of them", x=78),
    line(245, "SKILLS"),
    line(262, "Python, Postgres, Kubernetes and many other tools of the trade"),
]


def test_a_sample_resume_gives_sensible_sections():
    blocks = pdf.parse_pdf(make_pdf(RESUME))

    assert summary(blocks) == [
        ("heading", 1, "Maya Example"),
        ("paragraph", 0, "maya@example.com | github.com/maya"),
        ("heading", 2, "Experience"),
        ("paragraph", 0, "Engineer, Example Co 2020 - 2024"),
        (
            "paragraph",
            0,
            "Worked on the platform team, which runs the services that\nother teams build on.",
        ),
        ("list_item", 1, "Built a job queue used by three teams, replacing a set of\nscripts run by hand"),
        ("list_item", 1, "Led a team of two"),
        ("list_item", 2, "Hired one of them"),
        ("heading", 3, "SKILLS"),
        ("paragraph", 0, "Python, Postgres, Kubernetes and many other tools of the trade"),
    ]
    assert blocks[1].links == (Link("github.com/maya", "https://github.com/maya"),)
    assert {b.page for b in blocks} == {1}


def test_embedded_hyperlinks_are_attached_to_their_text():
    buffer = BytesIO()
    drawing = canvas.Canvas(buffer, pagesize=A4)
    drawing.setFont(NORMAL, 10)
    drawing.drawString(50, 700, "See the live demo of the queue project here")
    start = 50 + drawing.stringWidth("See the ", NORMAL, 10)
    end = start + drawing.stringWidth("live demo", NORMAL, 10)
    drawing.linkURL("https://example.com/demo", (start, 697, end, 710))
    drawing.linkURL("https://example.com/icon", (500, 680, 512, 692))  # no text under it
    drawing.linkURL("mailto:maya@example.com", (50, 697, 60, 710))
    drawing.save()

    (block,) = pdf.parse_pdf(buffer.getvalue())

    assert block.links == (
        Link("live demo", "https://example.com/demo"),
        Link("https://example.com/icon", "https://example.com/icon"),
    )


def test_two_columns_are_read_one_after_the_other():
    page = [line(50, "Maya Example, a platform engineer in a fictional town who writes a lot", 12)]
    for i in range(6):
        page.append(line(90 + i * 14, f"Left column line number {i}"))
        page.append(line(90 + i * 14, f"Right column line number {i}", x=330))

    texts = "\n".join(b.text for b in pdf.parse_pdf(make_pdf(page))).split("\n")

    assert texts[1:7] == [f"Left column line number {i}" for i in range(6)]
    assert texts[7:] == [f"Right column line number {i}" for i in range(6)]


def test_page_numbers_and_repeated_headers_are_dropped():
    pages = [
        [
            line(30, "Maya Example - Portfolio"),
            line(100, f"This is what page number {n} says about the work."),
            line(800, f"Page {n} of 3"),
        ]
        for n in (1, 2, 3)
    ]

    blocks = pdf.parse_pdf(make_pdf(*pages))

    assert [(b.page, b.text) for b in blocks] == [
        (1, "Maya Example - Portfolio"),
        (1, "This is what page number 1 says about the work."),
        (2, "This is what page number 2 says about the work."),
        (3, "This is what page number 3 says about the work."),
    ]


def test_a_scanned_pdf_fails_with_a_clear_message():
    buffer = BytesIO()
    drawing = canvas.Canvas(buffer, pagesize=A4)
    drawing.drawImage(ImageReader(Image.new("RGB", (100, 140), "gray")), 0, 0, WIDTH, HEIGHT)
    drawing.save()

    with pytest.raises(PermanentError, match="probably a scan"):
        pdf.parse_pdf(buffer.getvalue())


def test_a_password_protected_pdf_fails_with_a_clear_message():
    data = make_pdf(RESUME, encrypt="made-up-password")

    with pytest.raises(PermanentError, match="password protected"):
        pdf.parse_pdf(data)


def test_a_damaged_pdf_fails_permanently():
    with pytest.raises(PermanentError, match="couldn't be read"):
        pdf.parse_pdf(b"%PDF-1.7 and then nothing useful")


def test_too_many_pages_are_refused(monkeypatch):
    monkeypatch.setattr(pdf, "MAX_PAGES", 2)

    with pytest.raises(PermanentError, match="more than 2 pages"):
        pdf.parse_pdf(make_pdf(RESUME, RESUME, RESUME))


def test_right_aligned_dates_stay_with_their_line():
    page = []
    for i, y in enumerate(range(80, 380, 50)):
        page += [
            line(y, f"Role {i}, Co {i}", font=BOLD),
            line(y, "Jan 2020 - Mar 2021", x=470),
            line(y + 14, f"• Did thing {i}", x=60),
        ]

    texts = [b.text for b in pdf.parse_pdf(make_pdf(page))]

    assert texts[:2] == ["Role 0, Co 0 Jan 2020 - Mar 2021", "Did thing 0"]


@pytest.mark.parametrize("offset", [0, 5])  # sidebar rows level with the main text, or not
def test_a_narrow_sidebar_is_not_mixed_into_the_main_column(offset):
    sidebar = ["CONTACT", "Python", "Go", "SQL", "Docker", "AWS"]
    page = [line(100 + i * 14, word, x=40) for i, word in enumerate(sidebar)]
    main = [f"Main column sentence {i} describes a piece of made-up work." for i in range(12)]
    page += [line(100 + offset + i * 14, text, x=190) for i, text in enumerate(main)]

    blocks = pdf.parse_pdf(make_pdf(page))
    lines = "\n".join(b.text for b in blocks).split("\n")

    assert lines == sidebar + main
    assert [b.text for b in blocks if b.kind == "heading"] == ["CONTACT"]  # not SQL or AWS


def test_labels_stay_with_their_values():
    rows = [("Languages:", "Python, Go"), ("Cloud:", "AWS"), ("Tools:", "Docker"), ("Data:", "SQL")]
    page = []
    for i, (label, value) in enumerate(rows):
        page += [line(100 + i * 14, label), line(100 + i * 14, value, x=200)]

    texts = "\n".join(b.text for b in pdf.parse_pdf(make_pdf(page))).split("\n")

    assert texts == [f"{label} {value}" for label, value in rows]
