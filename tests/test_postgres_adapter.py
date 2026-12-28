import os
import unittest
from unittest.mock import patch

import studio_db


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "PostgreSQL CI service is not configured")
class PostgresAdapterTests(unittest.TestCase):
    def test_postgres_schema_seeds_idempotently_and_enforces_immutable_assets(self):
        with patch.object(studio_db, "DATABASE_URL", os.environ["TEST_DATABASE_URL"]):
            studio_db.init_db()
            studio_db.init_db()
            with studio_db.connect() as conn:
                channel = conn.execute(
                    "SELECT id FROM channels WHERE slug=?", ("makeup-story",)
                ).fetchone()
                self.assertIsNotNone(channel)
                count = conn.execute(
                    "SELECT COUNT(*) AS count FROM characters WHERE channel_id=?",
                    (channel["id"],),
                ).fetchone()["count"]
                self.assertEqual(count, 3)
                asset = conn.execute(
                    "INSERT INTO master_assets(channel_id,filename,storage_path,sha256,version,created_by) VALUES (?,?,?,?,?,?) RETURNING id",
                    (channel["id"], "pg-test.txt", "/tmp/pg-test.txt", "abc123", 1, "owner"),
                ).fetchone()
                asset_id = asset["id"]
            with self.assertRaises(Exception):
                with studio_db.connect() as conn:
                    conn.execute(
                        "UPDATE master_assets SET filename=? WHERE id=?",
                        ("tampered.txt", asset_id),
                    )
            with self.assertRaises(Exception):
                with studio_db.connect() as conn:
                    conn.execute("DELETE FROM master_assets WHERE id=?", (asset_id,))


if __name__ == "__main__":
    unittest.main()
