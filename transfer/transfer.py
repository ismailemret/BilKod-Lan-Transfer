"""File transfer metadata and hashing functionality."""

import hashlib
import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath, PureWindowsPath

from contracts.models import TransferOffer
from utils.logger import get_logger


DEFAULT_HASH_CHUNK_SIZE = 1024 * 1024
TRANSFER_CHUNK_SIZE_BYTES = 64 * 1024
logger = get_logger(__name__)


def validate_filename(filename: str) -> str:
    """Reject filenames that can escape the destination directory."""
    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("Filename must not be empty")
    if filename in {".", ".."}:
        raise ValueError("Filename must not be a directory marker")
    if "/" in filename or "\\" in filename:
        raise ValueError("Filename must not contain path separators")
    if PurePosixPath(filename).is_absolute() or PureWindowsPath(filename).is_absolute():
        raise ValueError("Filename must not be an absolute path")
    if "\x00" in filename or any(ord(character) < 32 for character in filename):
        raise ValueError("Filename must not contain control characters")
    if ":" in filename or any(character in '<>:"|?*' for character in filename):
        raise ValueError("Filename contains an invalid Windows character")
    return filename


def verify_file_sha256(
    file_path: str | Path,
    expected_sha256: str,
) -> bool:
    """Verify a file digest using chunked reads."""
    if not expected_sha256 or len(expected_sha256) != 64:
        raise ValueError("Expected SHA-256 digest is malformed")
    try:
        int(expected_sha256, 16)
    except ValueError as error:
        raise ValueError("Expected SHA-256 digest is malformed") from error

    actual_sha256, _ = calculate_file_sha256(file_path)
    return actual_sha256.lower() == expected_sha256.lower()


def iter_file_chunks(file_path: str | Path) -> Iterator[bytes]:
    """Yield file contents in chunks no larger than 64 KB."""
    path = Path(file_path)

    try:
        with path.open("rb") as file:
            while chunk := file.read(TRANSFER_CHUNK_SIZE_BYTES):
                yield chunk
    except OSError:
        logger.exception("Unable to read file in transfer chunks: %s", path)
        raise


def calculate_file_sha256(
    file_path: str | Path,
    chunk_size: int = DEFAULT_HASH_CHUNK_SIZE,
) -> tuple[str, int]:
    """Return a file's SHA-256 digest and byte count using bounded memory."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")

    path = Path(file_path)
    digest = hashlib.sha256()
    file_size_bytes = 0

    try:
        with path.open("rb") as file:
            while chunk := file.read(chunk_size):
                digest.update(chunk)
                file_size_bytes += len(chunk)
    except OSError:
        logger.exception("Unable to read file for SHA-256 calculation: %s", path)
        raise

    return digest.hexdigest(), file_size_bytes


def create_transfer_offer(
    file_path: str | Path,
    sender_id: str,
    transfer_id: str | None = None,
    chunk_size: int = DEFAULT_HASH_CHUNK_SIZE,
) -> TransferOffer:
    """Build transfer metadata without loading or sending the file contents."""
    if not sender_id:
        raise ValueError("sender_id must not be empty")
    if transfer_id is not None and not transfer_id:
        raise ValueError("transfer_id must not be empty")

    path = Path(file_path)
    expected_sha256, file_size_bytes = calculate_file_sha256(path, chunk_size)

    return TransferOffer(
        transfer_id=transfer_id if transfer_id is not None else uuid.uuid4().hex,
        sender_id=sender_id,
        filename=path.name,
        file_size_bytes=file_size_bytes,
        expected_sha256=expected_sha256,
    )
