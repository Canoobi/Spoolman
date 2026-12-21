"""Storage of files that requesters attach to their print requests."""

import re
import secrets
from collections.abc import AsyncIterator
from pathlib import Path

from spoolman import env

MAX_FILE_SIZE = 50 * 1024 * 1024
MAX_FILES = 10
MAX_NAME_LENGTH = 255
ALLOWED_SUFFIXES = {".stl", ".3mf", ".step", ".stp"}


class FileRefusedError(Exception):
    """The file has an unsuitable name, is empty, or there are too many already."""


class FileTooLargeError(Exception):
    """The file is larger than allowed."""


class StorageFullError(Exception):
    """All files together would take up more space than allowed."""


def clean_name(name: str) -> str:
    """Return the bare file name, or refuse it if the file type is not allowed."""
    name = re.sub(r"[\x00-\x1f\x7f]", "", re.split(r"[\\/]", name)[-1]).strip()
    if len(name) > MAX_NAME_LENGTH or Path(name).suffix.lower() not in ALLOWED_SUFFIXES:
        raise FileRefusedError("Erlaubt sind STL, 3MF und STEP.")
    return name


def path_of(stored_name: str) -> Path:
    """Return where a file is stored. The name on disk is random and says nothing about the original."""
    return env.get_data_dir() / "print_request_files" / stored_name


def used_storage() -> int:
    """Return how many bytes all stored files take up together."""
    directory = path_of("")
    return sum(path.stat().st_size for path in directory.iterdir()) if directory.is_dir() else 0


async def store(chunks: AsyncIterator[bytes]) -> tuple[str, int]:
    """Write the content to disk and return its stored name and size. Nothing is left behind on failure."""
    stored_name = secrets.token_hex(16)
    path = path_of(stored_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    free = env.get_print_request_storage_limit() - used_storage()
    size = 0
    try:
        with path.open("wb") as file:
            async for chunk in chunks:
                size += len(chunk)
                if size > MAX_FILE_SIZE:
                    raise FileTooLargeError(f"Eine Datei darf höchstens {MAX_FILE_SIZE // 1024 // 1024} MB groß sein.")
                if size > free:
                    raise StorageFullError("Der Speicher für Dateien ist voll. Bitte gib uns direkt Bescheid.")
                file.write(chunk)
        if size == 0:
            raise FileRefusedError("Die Datei ist leer.")
    except BaseException:
        remove(stored_name)
        raise
    return stored_name, size


def remove(stored_name: str) -> None:
    """Delete a stored file, if it is still there."""
    path_of(stored_name).unlink(missing_ok=True)
