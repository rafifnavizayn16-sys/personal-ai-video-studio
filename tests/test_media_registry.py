import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import media_registry


class MasterAssetRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_path = self.root / "test.sqlite3"
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""CREATE TABLE master_assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id INTEGER,
                filename TEXT NOT NULL,
                storage_path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                version INTEGER NOT NULL,
                created_by TEXT NOT NULL DEFAULT 'owner',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(channel_id,filename,version)
            )""")
        self.media_path = self.root / "reference.txt"
        self.media_path.write_text("immutable master reference", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def connect_test_db(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def test_registers_checksum_and_increments_versions(self):
        with patch.object(media_registry, "connect", self.connect_test_db), patch.object(media_registry, "DATABASE_URL", ""):
            first = media_registry.register_master_asset(1, self.media_path, "reference.txt")
            second = media_registry.register_master_asset(1, self.media_path, "reference.txt")
        expected = hashlib.sha256(self.media_path.read_bytes()).hexdigest()
        self.assertEqual(first["version"], 1)
        self.assertEqual(second["version"], 2)
        self.assertEqual(first["sha256"], expected)
        self.assertEqual(second["sha256"], expected)

    def test_rejects_symbolic_link(self):
        link = self.root / "linked-reference.txt"
        link.symlink_to(self.media_path)
        with self.assertRaises(ValueError):
            media_registry.register_master_asset(1, link, "linked-reference.txt")

    def test_rejects_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            media_registry.register_master_asset(1, self.root / "missing.txt", "missing.txt")


if __name__ == "__main__":
    unittest.main()
