import uuid

import pytest

from app.storage.files import FileRef, LocalFileStorage

MAYA, SAM, DOC = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


@pytest.fixture
def root(tmp_path):
    return tmp_path / "uploads"


@pytest.fixture
def storage(root):
    return LocalFileStorage(root)


def stored_files(folder):
    """Every file under a folder, as paths relative to it."""
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def test_a_file_lands_in_its_owners_folder(storage, root):
    storage.save(FileRef.for_upload(MAYA, DOC, 1, "Maya Resume.PDF"), b"made-up resume")

    assert stored_files(root) == [f"{MAYA}/{DOC}/v1/original.pdf"]


def test_a_saved_file_can_be_read_back(storage):
    file = FileRef.for_upload(MAYA, DOC, 1, "notes.md")
    storage.save(file, b"# Notes")

    with storage.open(file) as stored:
        assert stored.read() == b"# Notes"


@pytest.mark.parametrize(
    "filename",
    [
        "../../../../escaped.pdf",
        "/etc/escaped.pdf",
        "..\\..\\escaped.pdf",
        f"../{SAM}/escaped.pdf",
        "nul\x00byte.pdf",
        "a" * 5000 + ".pdf",
    ],
)
def test_path_tricks_in_a_filename_are_ignored(storage, tmp_path, filename):
    storage.save(FileRef.for_upload(MAYA, DOC, 1, filename), b"data")

    assert stored_files(tmp_path) == [f"uploads/{MAYA}/{DOC}/v1/original.pdf"]


@pytest.mark.parametrize(
    "filename",
    ["", "..", "no-extension", "../../etc/passwd", ".env", "a.", "a.p df", "a.pdf\x00",
     "a.pdf/..", "a.\\..\\x", "a." + "x" * 11],
)
def test_filenames_without_a_simple_extension_are_refused(filename):
    with pytest.raises(ValueError):
        FileRef.for_upload(MAYA, DOC, 1, filename)


@pytest.mark.parametrize(
    "owner_id, document_id, version, extension",
    [
        ("..", DOC, 1, "pdf"),
        (MAYA, "../..", 1, "pdf"),
        (MAYA, DOC, 0, "pdf"),
        (MAYA, DOC, "1/../..", "pdf"),
        (MAYA, DOC, 1, "pdf/../.."),
    ],
)
def test_a_reference_cannot_be_built_from_unsafe_parts(owner_id, document_id, version, extension):
    with pytest.raises(ValueError):
        FileRef(owner_id, document_id, version, extension)


def test_two_owners_files_stay_apart(storage):
    mayas = FileRef(MAYA, DOC, 1, "txt")
    sams = FileRef(SAM, DOC, 1, "txt")  # even with the same document ID
    storage.save(mayas, b"maya")
    storage.save(sams, b"sam")

    with storage.open(mayas) as stored:
        assert stored.read() == b"maya"


def test_an_original_is_never_overwritten(storage):
    file = FileRef(MAYA, DOC, 1, "txt")
    storage.save(file, b"first")

    with pytest.raises(FileExistsError):
        storage.save(file, b"second")
    with storage.open(file) as stored:
        assert stored.read() == b"first"


def test_deleting_removes_the_file_and_its_empty_folders(storage, root):
    file = FileRef(MAYA, DOC, 1, "txt")
    storage.save(file, b"data")

    storage.delete(file)
    storage.delete(file)  # a retry is fine

    assert not (root / str(MAYA) / str(DOC)).exists()
    with pytest.raises(FileNotFoundError):
        storage.open(file)


def test_deleting_one_version_keeps_the_others(storage, root):
    first, second = FileRef(MAYA, DOC, 1, "txt"), FileRef(MAYA, DOC, 2, "txt")
    storage.save(first, b"one")
    storage.save(second, b"two")

    storage.delete(first)

    assert stored_files(root) == [second.key]
