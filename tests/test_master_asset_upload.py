import io
import tempfile
import unittest
from pathlib import Path
from werkzeug.datastructures import FileStorage

from master_asset_upload import store_reference_upload


class MasterAssetUploadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def upload(self, name, data):
        return FileStorage(stream=io.BytesIO(data), filename=name)

    def test_stores_valid_upload_with_safe_unique_name(self):
        path, original, size = store_reference_upload(
            self.upload("../../reference image.png", b"image-data"), self.root
        )
        self.assertTrue(path.exists())
        self.assertEqual(path.parent, self.root)
        self.assertEqual(path.suffix, ".png")
        self.assertNotIn("..", path.name)
        self.assertEqual(original, "reference_image.png")
        self.assertEqual(size, 10)

    def test_rejects_unsupported_extension(self):
        with self.assertRaises(ValueError):
            store_reference_upload(self.upload("payload.exe", b"no"), self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_rejects_empty_upload(self):
        with self.assertRaises(ValueError):
            store_reference_upload(self.upload("empty.pdf", b""), self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_enforces_size_limit_and_cleans_partial_file(self):
        with self.assertRaises(ValueError):
            store_reference_upload(self.upload("large.pdf", b"12345"), self.root, max_bytes=4)
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
