import hashlib
import tempfile
import unittest
from pathlib import Path

from storage.storage import (
    HashMismatchError,
    InvalidFilenameError,
    TransferCancelledError,
    cancel_transfer,
    finalize_received_file,
    get_destination_path,
    save_chunks_to_temp_file,
)


class IntegrityCleanupTests(unittest.TestCase):
    def test_matching_hash_promotes_part_to_final_file(self):
        payload = b"verified transfer payload"
        expected_hash = hashlib.sha256(payload).hexdigest()

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            part_path = save_chunks_to_temp_file(
                root, "received.bin", [payload[:8], payload[8:]]
            )
            final_path = finalize_received_file(
                root, "received.bin", part_path, expected_hash
            )

            self.assertEqual(final_path, (root / "received.bin").resolve())
            self.assertEqual(final_path.read_bytes(), payload)
            self.assertFalse(part_path.exists())

    def test_hash_mismatch_removes_partial_file(self):
        payload = b"corrupted transfer payload"
        wrong_hash = hashlib.sha256(b"different payload").hexdigest()

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            part_path = save_chunks_to_temp_file(
                root, "received.bin", [payload]
            )

            with self.assertRaises(HashMismatchError):
                finalize_received_file(
                    root, "received.bin", part_path, wrong_hash
                )

            self.assertFalse(part_path.exists())
            self.assertFalse((root / "received.bin").exists())

    def test_cancel_callback_removes_partial_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            with self.assertRaises(TransferCancelledError):
                save_chunks_to_temp_file(
                    root,
                    "cancelled.bin",
                    [b"part of the transfer"],
                    cancel_requested=lambda: True,
                )

            self.assertFalse((root / "cancelled.bin.part").exists())
            self.assertEqual(list(root.glob(".bilkod-*.tmp")), [])

    def test_explicit_cancel_removes_existing_part_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            part_path = root / "cancelled.bin.part"
            part_path.write_bytes(b"partial")

            self.assertTrue(cancel_transfer(part_path))
            self.assertFalse(part_path.exists())

    def test_untrusted_filename_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for unsafe_name in ("../evil.exe", r"..\evil.exe", "/tmp/evil.exe", "C:\\evil.exe"):
                with self.subTest(filename=unsafe_name):
                    with self.assertRaises(InvalidFilenameError):
                        get_destination_path(root, unsafe_name)
            self.assertEqual(list(root.iterdir()), [])

    def test_untrusted_filename_removes_existing_partial_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            part_path = root / "incoming.part"
            part_path.write_bytes(b"unsafe")

            with self.assertRaises(InvalidFilenameError):
                finalize_received_file(
                    root,
                    "../evil.exe",
                    part_path,
                    hashlib.sha256(b"unsafe").hexdigest(),
                )

            self.assertFalse(part_path.exists())
            self.assertEqual(list(root.iterdir()), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
