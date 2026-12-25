"""Turn an uploaded file into blocks, choosing the parser by its extension."""

from pathlib import PurePosixPath

from app.ingestion.parse.blocks import Block
from app.ingestion.parse.markdown import parse_markdown
from app.ingestion.parse.pdf import parse_pdf
from app.ingestion.parse.text import parse_text
from app.ingestion.parse.word import parse_docx

PARSERS = {
    ".pdf": parse_pdf,
    ".docx": parse_docx,
    ".md": parse_markdown,
    ".markdown": parse_markdown,
    ".txt": parse_text,
}


def parse_file(filename: str, data: bytes) -> list[Block]:
    return PARSERS[PurePosixPath(filename).suffix.lower()](data)
