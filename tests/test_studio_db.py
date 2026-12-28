import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import studio_db


class StudioDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test-studio.sqlite3"
        self.path_patch = patch.object(studio_db, "DB_PATH", self.db_path)
        self.path_patch.start()
        studio_db.init_db()

    def tearDown(self):
        self.path_patch.stop()
        self.temp_dir.cleanup()

    def test_initial_channels_and_characters_are_seeded(self):
        with studio_db.connect() as conn:
            channels = [row["slug"] for row in conn.execute("SELECT slug FROM channels")]
            characters = [row["name"] for row in conn.execute("SELECT name FROM characters")]
        self.assertEqual(set(channels), {"makeup-story", "sang-misteri", "doctor-stories"})
        self.assertEqual(set(characters), {"Razza", "Tio", "Tania"})

    def test_master_reference_cannot_be_updated_or_deleted(self):
        with studio_db.connect() as conn:
            channel_id = conn.execute(
                "SELECT id FROM channels WHERE slug='makeup-story'"
            ).fetchone()["id"]
            conn.execute(
                """INSERT INTO master_assets
                   (channel_id, filename, storage_path, sha256, version)
                   VALUES (?, 'reference.mp4', '/data/reference.mp4', 'abc123', 1)""",
                (channel_id,),
            )
            with self.assertRaises(Exception):
                conn.execute("UPDATE master_assets SET filename='changed.mp4' WHERE id=1")
            with self.assertRaises(Exception):
                conn.execute("DELETE FROM master_assets WHERE id=1")


if __name__ == "__main__":
    unittest.main()
