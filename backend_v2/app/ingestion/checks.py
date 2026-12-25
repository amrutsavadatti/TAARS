"""Checks on an uploaded file, before anything is stored."""

import zipfile
from io import BytesIO
from pathlib import PurePosixPath

ALLOWED_EXTENSIONS = (".pdf", ".docx", ".md", ".markdown", ".txt")
MAX_FILENAME_LENGTH = 200


class UploadRejected(ValueError):
    """The message is shown to the owner."""


def clean_filename(filename: str) -> str:
    """The name to show the owner: no folders or control characters, not too long."""
    name = PurePosixPath(filename.replace("\\", "/")).name
    name = "".join(character for character in name if character.isprintable()).strip()
    suffix = PurePosixPath(name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise UploadRejected("Upload a PDF, DOCX, Markdown or plain text file.")
    stem = name[: -len(suffix)]
    return stem[: MAX_FILENAME_LENGTH - len(suffix)] + suffix


def check_content(filename: str, data: bytes) -> None:
    """Check that the content is what the extension says it is."""
    if not data:
        raise UploadRejected("The file is empty.")
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise UploadRejected("This isn't a PDF file.")
    elif suffix == ".docx":
        if not _is_word_document(data):
            raise UploadRejected("This isn't a Word (.docx) document.")
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise UploadRejected("Text files must be saved as UTF-8.") from None
        if "\x00" in text:
            raise UploadRejected("This isn't a text file.")


def _is_word_document(data: bytes) -> bool:
    # A .docx file is a zip archive. Only its list of names is read here.
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            return "word/document.xml" in archive.namelist()
    except zipfile.BadZipFile:
        return False
