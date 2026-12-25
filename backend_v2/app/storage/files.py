"""Storage for original uploaded files.

A file is addressed by owner, document and version, never by a path or by the
name it was uploaded with. Only the extension of that name is kept:

    {owner_id}/{document_id}/v{version}/original.{extension}
"""

import re
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Protocol

EXTENSION = re.compile(r"[a-z0-9]{1,10}")


@dataclass(frozen=True)
class FileRef:
    """Which stored file is meant. Checked here, so storage can trust it."""

    owner_id: uuid.UUID
    document_id: uuid.UUID
    version: int
    extension: str

    def __post_init__(self) -> None:
        # Type hints aren't enforced, and a string such as ".." must not get through.
        if not isinstance(self.owner_id, uuid.UUID) or not isinstance(self.document_id, uuid.UUID):
            raise ValueError("owner_id and document_id must be UUIDs")
        if type(self.version) is not int or self.version < 1:
            raise ValueError("version must be a whole number from 1")
        if not EXTENSION.fullmatch(self.extension):
            raise ValueError("the file needs a simple extension, such as .pdf")

    @classmethod
    def for_upload(
        cls, owner_id: uuid.UUID, document_id: uuid.UUID, version: int, filename: str
    ) -> "FileRef":
        extension = PurePosixPath(filename).suffix.removeprefix(".").lower()
        return cls(owner_id, document_id, version, extension)

    @property
    def key(self) -> str:
        return f"{self.owner_id}/{self.document_id}/v{self.version}/original.{self.extension}"


class FileStorage(Protocol):
    """What the rest of the app uses, so another store can replace local disk."""

    def save(self, file: FileRef, data: bytes) -> None:
        """Store a new file. Raises FileExistsError: originals are never changed."""

    def open(self, file: FileRef) -> BinaryIO:
        """Open for reading. Raises FileNotFoundError."""

    def delete(self, file: FileRef) -> None:
        """Remove the file. Deleting a missing file is not an error."""


class LocalFileStorage:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, file: FileRef) -> Path:
        return self.root / file.key

    def save(self, file: FileRef, data: bytes) -> None:
        path = self._path(file)
        path.parent.mkdir(parents=True, exist_ok=True)
        # "x" fails if the file exists.
        with path.open("xb") as target:
            try:
                target.write(data)
                target.flush()
            except OSError:
                path.unlink()  # don't leave half a file, for example on a full disk
                raise

    def open(self, file: FileRef) -> BinaryIO:
        return self._path(file).open("rb")

    def delete(self, file: FileRef) -> None:
        path = self._path(file)
        path.unlink(missing_ok=True)
        # Remove the version and document folders if nothing is left in them.
        for folder in (path.parent, path.parent.parent):
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
