import pytest

from app.ingestion.parse.blocks import Link
from app.ingestion.parse.text import parse_text
from app.ingestion.parse.urls import find_links

SAMPLE = """MAYA EXAMPLE
maya@example.com | www.maya.example.com

EXPERIENCE
Engineer, Example Co
2020 - 2024

- Built a queue
  used by three teams
- Led a team (https://example.com/team).
    * Hired two people

That is all.
"""


def test_structure_and_links_are_kept_in_order():
    blocks = parse_text(SAMPLE.encode())

    assert [(b.kind, b.level, b.text) for b in blocks] == [
        ("heading", 1, "MAYA EXAMPLE"),
        ("paragraph", 0, "maya@example.com | www.maya.example.com"),
        ("heading", 1, "EXPERIENCE"),
        ("paragraph", 0, "Engineer, Example Co\n2020 - 2024"),
        ("list_item", 1, "Built a queue\nused by three teams"),
        ("list_item", 1, "Led a team (https://example.com/team)."),
        ("list_item", 3, "Hired two people"),
        ("paragraph", 0, "That is all."),
    ]
    assert [link for block in blocks for link in block.links] == [
        Link("www.maya.example.com", "https://www.maya.example.com"),
        Link("https://example.com/team", "https://example.com/team"),
    ]


@pytest.mark.parametrize(
    "text, urls",
    [
        ("See https://example.com/a.", ["https://example.com/a"]),
        ("(https://en.wikipedia.org/wiki/Set_(maths))", ["https://en.wikipedia.org/wiki/Set_(maths)"]),
        ("linkedin.com/in/maya, github.com/maya",
         ["https://linkedin.com/in/maya", "https://github.com/maya"]),
        ("ASP.NET, Node.js, CI/CD, maya@example.com/x, e.g. this", []),
    ],
)
def test_finding_urls(text, urls):
    assert [link.url for link in find_links(text)] == urls
