import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import studio_db
import app as studio_app


class MasterReferenceRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(studio_db, "DB_PATH", Path(self.temp.name) / "route.sqlite3")
        self.db_patch.start()
        self.storage_patch = patch.object(studio_app, "MASTER_ASSET_DIR", Path(self.temp.name) / "master")
        self.storage_patch.start()
        studio_db.init_db()
        studio_app.app.config.update(TESTING=True, SECRET_KEY="test-secret")
        self.client = studio_app.app.test_client()
        with self.client.session_transaction() as session:
            session["logged_in"] = True
            session["_csrf_token"] = "route-test-csrf"

    def tearDown(self):
        self.storage_patch.stop()
        self.db_patch.stop()
        self.temp.cleanup()

    def test_page_requires_login(self):
        client = studio_app.app.test_client()
        response = client.get("/studio/references")
        self.assertEqual(response.status_code, 302)

    def test_owner_can_upload_versioned_reference_and_audit_is_written(self):
        response = self.client.get("/studio/references")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Master References", response.data)
        for expected_version in (1, 2):
            response = self.client.post(
                "/studio/references",
                data={
                    "_csrf_token": "route-test-csrf",
                    "channel_slug": "makeup-story",
                    "reference": (io.BytesIO(b"reference bytes"), "character-notes.txt"),
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(response.status_code, 302)
        with studio_db.connect() as conn:
            rows = conn.execute(
                "SELECT filename,version,sha256,storage_path FROM master_assets ORDER BY version"
            ).fetchall()
            logs = conn.execute(
                "SELECT COUNT(*) AS count FROM activity_logs WHERE action='master_reference_uploaded'"
            ).fetchone()
        self.assertEqual([row["version"] for row in rows], [1, 2])
        self.assertEqual([row["filename"] for row in rows], ["character-notes.txt", "character-notes.txt"])
        self.assertEqual(logs["count"], 2)
        self.assertTrue(all(Path(row["storage_path"]).is_file() for row in rows))

    def test_unsupported_file_is_not_registered(self):
        response = self.client.post(
            "/studio/references",
            data={
                "_csrf_token": "route-test-csrf",
                "channel_slug": "makeup-story",
                "reference": (io.BytesIO(b"not allowed"), "payload.exe"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)
        with studio_db.connect() as conn:
            count = conn.execute("SELECT COUNT(*) AS count FROM master_assets").fetchone()["count"]
        self.assertEqual(count, 0)


    def test_upload_requires_csrf_token(self):
        response = self.client.post(
            "/studio/references",
            data={
                "channel_slug": "makeup-story",
                "reference": (io.BytesIO(b"reference bytes"), "notes.txt"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        with studio_db.connect() as conn:
            count = conn.execute("SELECT COUNT(*) AS count FROM master_assets").fetchone()["count"]
        self.assertEqual(count, 0)

    def test_uploaded_master_record_is_immutable(self):
        response = self.client.post(
            "/studio/references",
            data={
                "_csrf_token": "route-test-csrf",
                "channel_slug": "makeup-story",
                "reference": (io.BytesIO(b"reference bytes"), "notes.txt"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)
        with studio_db.connect() as conn:
            with self.assertRaises(Exception):
                conn.execute("UPDATE master_assets SET filename='tampered.txt' WHERE id=1")
            with self.assertRaises(Exception):
                conn.execute("DELETE FROM master_assets WHERE id=1")

if __name__ == "__main__":
    unittest.main()
