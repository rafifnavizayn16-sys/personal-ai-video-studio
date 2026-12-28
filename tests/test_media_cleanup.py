import os
import tempfile
import unittest
from pathlib import Path

from media_cleanup import cleanup_media


class MediaCleanupTests(unittest.TestCase):
    def test_removes_only_expired_files_in_disposable_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            uploads = Path(tmp) / "uploads"
            outputs = Path(tmp) / "outputs"
            uploads.mkdir()
            outputs.mkdir()
            stale_upload = uploads / "stale.mp4"
            fresh_upload = uploads / "fresh.mp4"
            stale_output = outputs / "stale.mp4"
            fresh_output = outputs / "fresh.mp4"
            for path in (stale_upload, fresh_upload, stale_output, fresh_output):
                path.write_bytes(b"x")
            now = 2_000_000_000
            os.utime(stale_upload, (now - 25 * 3600, now - 25 * 3600))
            os.utime(stale_output, (now - 8 * 86400, now - 8 * 86400))
            os.utime(fresh_upload, (now - 60, now - 60))
            os.utime(fresh_output, (now - 60, now - 60))

            result = cleanup_media(uploads, outputs, now=now)

            self.assertEqual(result, {"uploads_removed": 1, "outputs_removed": 1})
            self.assertFalse(stale_upload.exists())
            self.assertFalse(stale_output.exists())
            self.assertTrue(fresh_upload.exists())
            self.assertTrue(fresh_output.exists())

    def test_missing_directories_are_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = cleanup_media(Path(tmp) / "missing-u", Path(tmp) / "missing-o", now=10)
            self.assertEqual(result, {"uploads_removed": 0, "outputs_removed": 0})


if __name__ == "__main__":
    unittest.main()
