from app.ingestion.parse.blocks import Block, Link
from app.ingestion.parse.markdown import parse_markdown

SAMPLE = b"""# Maya Example

Backend engineer. See [my site](https://maya.example.com "Home").

## Projects

- **Queue**: a job queue, code at github.com/maya/queue.
    - Handles `retries`
- Docs: <https://docs.example.org/queue>

```python
print("https://not-a-link.example.com")
```

| Skill | Years |
|-------|-------|
| [Python](https://python.org) | 5 |

### Notes

> Quoted text
wrapped over two lines.
"""


def parse(source: str) -> list[Block]:
    return parse_markdown(source.encode())


def test_headings_lists_code_and_links_are_kept_in_order():
    blocks = parse_markdown(SAMPLE)

    assert [(b.kind, b.level, b.text) for b in blocks] == [
        ("heading", 1, "Maya Example"),
        ("paragraph", 0, "Backend engineer. See my site."),
        ("heading", 2, "Projects"),
        ("list_item", 1, "Queue: a job queue, code at github.com/maya/queue."),
        ("list_item", 2, "Handles retries"),
        ("list_item", 1, "Docs: https://docs.example.org/queue"),
        ("code", 0, 'print("https://not-a-link.example.com")'),
        ("table", 0, "Skill | Years\nPython | 5"),
        ("heading", 3, "Notes"),
        ("paragraph", 0, "Quoted text wrapped over two lines."),
    ]
    assert [link for block in blocks for link in block.links] == [
        Link("my site", "https://maya.example.com"),
        Link("github.com/maya/queue", "https://github.com/maya/queue"),
        Link("https://docs.example.org/queue", "https://docs.example.org/queue"),
        Link("Python", "https://python.org"),
    ]


def test_reference_links_and_links_in_headings():
    (heading, _) = parse("## [Queue][q]\n\nText\n\n[q]: https://example.com/q_and_a")

    assert heading.links == (Link("Queue", "https://example.com/q_and_a"),)


def test_only_web_links_are_kept():
    (block,) = parse(
        "[mail](mailto:maya@example.com) [top](#top) [file](./cv.pdf) [bad](javascript:alert(1))"
    )

    assert block.links == ()
    assert block.text.startswith("mail top file")


def test_link_text_that_is_a_url_is_not_counted_twice():
    (block,) = parse("[https://example.com](https://example.com)")

    assert block.links == (Link("https://example.com", "https://example.com"),)


def test_html_keeps_text_and_links_and_drops_comments():
    blocks = parse(
        '<p align="center">\n  <a href="https://example.com/demo">Live demo</a>\n</p>\n\n'
        "<!-- private: salary 100k -->\n\n"
        'Inline <a href="https://example.com/x">here</a> <!-- hidden --> text.\n\n'
        "<script>\nsecret()\n</script>\n"
    )

    assert [b.text for b in blocks] == ["Live demo", "Inline here  text."]
    assert [link.url for b in blocks for link in b.links] == [
        "https://example.com/demo",
        "https://example.com/x",
    ]


def test_windows_line_endings_and_byte_order_mark():
    blocks = parse_markdown(b"\xef\xbb\xbf# Title\r\n\r\n- one\r\n- two\r\n")

    assert [b.text for b in blocks] == ["Title", "one", "two"]


def test_an_empty_document_has_no_blocks():
    assert parse("\n\n") == []


def test_an_empty_heading_does_not_turn_the_next_paragraph_into_one():
    assert parse("#\n\nJust text.") == [Block("paragraph", "Just text.")]


def test_a_link_with_no_visible_text_is_kept():
    (block,) = parse("[![](badge.png)](https://example.com/build)")

    assert block.links == (Link("https://example.com/build", "https://example.com/build"),)


def test_a_stray_closing_tag_does_not_hide_the_text_after_it():
    assert [b.text for b in parse("<div></script>Visible</div>")] == ["Visible"]


def test_bare_urls_inside_html_are_found():
    (block,) = parse("<p>Code at github.com/maya/queue</p>")

    assert [link.url for link in block.links] == ["https://github.com/maya/queue"]
