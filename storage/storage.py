"""Safe storage for files received in transfer chunks."""

import os
import tempfile
from collections.abc import Callable, Iterable
from pathlib import Path

from contracts.models import TransferChunk
from transfer.transfer import validate_filename, verify_file_sha256
from utils.logger import get_logger


logger = get_logger(__name__)


class InvalidFilenameError(ValueError):
    """Raised when an incoming filename is unsafe."""


class HashMismatchError(ValueError):
    """Raised when a received file's SHA-256 digest does not match."""

    def __init__(self, expected_sha256: str, actual_sha256: str) -> None:
        super().__init__(
            f"SHA-256 mismatch: expected {expected_sha256}, received {actual_sha256}"
        )
        self.expected_sha256 = expected_sha256
        self.actual_sha256 = actual_sha256


class TransferCancelledError(RuntimeError):
    """Raised when a transfer is cancelled."""


def get_destination_path(destination_directory: str | Path, filename: str) -> Path:
    """Return a safe destination path under an existing directory."""
    directory = Path(destination_directory)

    try:
        resolved_directory = directory.resolve(strict=True)
    except OSError:
        logger.exception("Unable to access destination directory: %s", directory)
        raise

    if not resolved_directory.is_dir():
        error = NotADirectoryError(f"Destination is not a directory: {directory}")
        logger.error("%s", error)
        raise error

    try:
        safe_filename = validate_filename(filename)
    except ValueError as error:
        logger.error("%s", error)
        raise InvalidFilenameError(str(error)) from error

    destination = resolved_directory / safe_filename
    try:
        if destination.resolve(strict=False).parent != resolved_directory:
            error = ValueError(f"Destination escapes its directory: {filename!r}")
            logger.error("%s", error)
            raise error
    except OSError:
        logger.exception("Unable to resolve destination path: %s", destination)
        raise

    return destination


def save_file(
    destination_directory: str | Path,
    filename: str,
    chunks: Iterable[bytes | TransferChunk],
    cancel_requested: Callable[[], bool] | None = None,
) -> Path:
    """Stream byte chunks to a file and return its final path.

    The destination file is replaced only after every chunk has been written.
    """
    destination = get_destination_path(destination_directory, filename)
    temporary_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=destination.parent,
            prefix=".bilkod-",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            chunk_iterator = iter(chunks)
            try:
                for chunk in chunk_iterator:
                    if cancel_requested is not None and cancel_requested():
                        raise TransferCancelledError(
                            "Transfer cancelled while receiving chunks"
                        )
                    data = chunk.data if isinstance(chunk, TransferChunk) else chunk
                    if not isinstance(data, bytes):
                        raise TypeError("Each chunk must contain bytes")
                    if isinstance(chunk, TransferChunk) and chunk.chunk_size_bytes != len(data):
                        raise ValueError("TransferChunk size does not match its data")
                    temporary_file.write(data)
            finally:
                close_iterator = getattr(chunk_iterator, "close", None)
                if callable(close_iterator):
                    close_iterator()

        os.replace(temporary_path, destination)
        return destination
    except (OSError, TypeError, ValueError, TransferCancelledError):
        logger.exception("Unable to save file to: %s", destination)
        raise
    finally:
        if temporary_path is not None and temporary_path.exists():
            try:
                temporary_path.unlink()
            except OSError:
                logger.exception("Unable to remove temporary file: %s", temporary_path)


def save_chunks_to_temp_file(
    destination_directory: str | Path,
    filename: str,
    chunks: Iterable[bytes | TransferChunk],
    cancel_requested: Callable[[], bool] | None = None,
) -> Path:
    """Write chunks in order to a safely named ``.part`` file."""
    return save_file(
        destination_directory,
        f"{filename}.part",
        chunks,
        cancel_requested,
    )


def cleanup_partial_file(part_path: str | Path) -> bool:
    """Close external handles and remove a partial temporary file."""
    path = Path(part_path)
    try:
        if path.exists():
            path.unlink()
            logger.info("Removed partial transfer file: %s", path)
            return True
        return False
    except OSError:
        logger.exception("Unable to remove partial transfer file: %s", path)
        raise


def cancel_transfer(part_path: str | Path) -> bool:
    """Clean partial transfer data after a user or system cancellation."""
    try:
        return cleanup_partial_file(part_path)
    except OSError:
        raise TransferCancelledError("Transfer cancelled and partial file cleanup failed") from None


def finalize_received_file(
    destination_directory: str | Path,
    filename: str,
    part_path: str | Path,
    expected_sha256: str,
) -> Path:
    """Verify a .part file and atomically promote it to the final filename."""
    partial = Path(part_path)

    try:
        destination = get_destination_path(destination_directory, filename)
        if not partial.is_file():
            raise FileNotFoundError(f"Partial transfer file not found: {partial}")

        if not verify_file_sha256(partial, expected_sha256):
            from transfer.transfer import calculate_file_sha256

            actual_sha256, _ = calculate_file_sha256(partial)
            cleanup_partial_file(partial)
            raise HashMismatchError(expected_sha256, actual_sha256)

        os.replace(partial, destination)
        logger.info("Verified and finalized received file: %s", destination)
        return destination
    except (OSError, ValueError):
        if isinstance(partial, Path) and partial.exists():
            cleanup_partial_file(partial)
        logger.exception("Received file integrity finalization failed: %s", partial)
        raise
