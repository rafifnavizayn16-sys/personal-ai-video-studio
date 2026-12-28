import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import studio_db
import app as studio_app


class AppSecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(
            studio_db, "DB_PATH", Path(self.temp_dir.name) / "app-test.sqlite3"
        )
        self.db_patch.start()
        studio_db.init_db()
        studio_app.app.config.update(TESTING=True, SECRET_KEY="test-secret")
        self.client = studio_app.app.test_client()

    def tearDown(self):
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def csrf_from_login(self):
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        match = re.search(
            rb'name="_csrf_token" value="([^"]+)"', response.data
        )
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def test_private_overview_requires_login(self):
        response = self.client.get("/api/studio/overview")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_login_and_csrf_protected_logout(self):
        token = self.csrf_from_login()
        with patch.dict(os.environ, {"APP_PASSWORD": "test-password"}):
            response = self.client.post(
                "/login",
                data={"_csrf_token": token, "password": "test-password"},
            )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.client.get("/api/studio/overview").status_code, 200
        )

        # Logout cannot be triggered by a cross-site GET request.
        self.assertEqual(self.client.get("/logout").status_code, 405)

        # A POST without the session CSRF token is rejected.
        self.assertEqual(self.client.post("/logout").status_code, 400)

        # The authenticated owner can log out with the token shown in the UI.
        home = self.client.get("/")
        match = re.search(
            rb'name="_csrf_token" value="([^"]+)"', home.data
        )
        self.assertIsNotNone(match)
        logout_token = match.group(1).decode()
        response = self.client.post(
            "/logout", data={"_csrf_token": logout_token}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.client.get("/api/studio/overview").status_code, 302
        )


if __name__ == "__main__":
    unittest.main()
