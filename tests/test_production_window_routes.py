import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import studio_db
import app as studio_app
from agent_orchestrator import ROLE_KEYS


class ProductionWindowRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(
            studio_db, "DB_PATH", Path(self.temp_dir.name) / "window-test.sqlite3"
        )
        self.db_patch.start()
        studio_db.init_db()
        studio_app.app.config.update(TESTING=True, SECRET_KEY="test-secret")
        self.client = studio_app.app.test_client()
        self._login()
        with studio_db.connect() as conn:
            channel = conn.execute(
                "SELECT id FROM channels WHERE slug='makeup-story'"
            ).fetchone()
            episode = conn.execute(
                "INSERT INTO episodes(channel_id,title) VALUES (?,?) RETURNING id",
                (channel["id"], "Test episode"),
            ).fetchone()
            self.episode_id = episode["id"]
            conn.execute(
                "INSERT INTO tasks(episode_id,role_key,title,status) VALUES (?,?,?,'pending')",
                (self.episode_id, "video_editor", "Video Editor"),
            )
            self.task_id = conn.execute(
                "SELECT id FROM tasks WHERE episode_id=?",
                (self.episode_id,),
            ).fetchone()["id"]

    def tearDown(self):
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def _csrf(self):
        response = self.client.get("/studio")
        self.assertEqual(response.status_code, 200)
        match = re.search(rb'name="_csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def _login(self):
        response = self.client.get("/login")
        match = re.search(rb'name="_csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match)
        with patch.dict("os.environ", {"APP_PASSWORD": "test-password"}):
            self.client.post(
                "/login",
                data={"_csrf_token": match.group(1).decode(), "password": "test-password"},
            )

    def test_task_cannot_start_outside_wib_window(self):
        token = self._csrf()
        with patch.object(studio_app, "is_production_window", return_value=False):
            response = self.client.post(
                f"/studio/tasks/{self.task_id}",
                data={"_csrf_token": token, "status": "in_progress", "notes": ""},
            )
        self.assertEqual(response.status_code, 302)
        with studio_db.connect() as conn:
            task = conn.execute(
                "SELECT status FROM tasks WHERE id=?", (self.task_id,)
            ).fetchone()
        self.assertEqual(task["status"], "pending")

    def test_head_producer_plan_is_blocked_outside_wib_window(self):
        token = self._csrf()
        with patch.object(studio_app, "is_production_window", return_value=False):
            with patch.object(studio_app.requests, "post") as api_call:
                response = self.client.post(
                    f"/studio/episodes/{self.episode_id}/generate-plan",
                    data={"_csrf_token": token},
                )
        self.assertEqual(response.status_code, 302)
        api_call.assert_not_called()


    def test_head_producer_plan_saves_nine_role_instructions(self):
        with studio_db.connect() as conn:
            for role_key in ROLE_KEYS:
                conn.execute(
                    "INSERT OR IGNORE INTO tasks(episode_id,role_key,title,status) VALUES (?,?,?,'pending')",
                    (self.episode_id, role_key, role_key),
                )
        plan = {
            "episode_logline": "Razza belajar tentang makeup.",
            "creative_direction": "Komedi ringan.",
            "tasks": {key: f"Instruksi {key}" for key in ROLE_KEYS},
            "owner_questions": [],
            "blocked_capabilities": ["Render 3D belum tersedia"],
        }
        class FakeResponse:
            def raise_for_status(self):
                return None
            def json(self):
                return {"content": [{"type": "text", "text": json.dumps(plan)}]}

        token = self._csrf()
        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"}):
            with patch.object(studio_app, "is_production_window", return_value=True):
                with patch.object(studio_app.requests, "post", return_value=FakeResponse()):
                    response = self.client.post(
                        f"/studio/episodes/{self.episode_id}/generate-plan",
                        data={"_csrf_token": token},
                    )
        self.assertEqual(response.status_code, 302)
        with studio_db.connect() as conn:
            saved = {
                row["role_key"]: row["notes"]
                for row in conn.execute(
                    "SELECT role_key,notes FROM tasks WHERE episode_id=?",
                    (self.episode_id,),
                )
            }
            log = conn.execute(
                "SELECT action FROM activity_logs WHERE entity_id=? AND action='plan_generated'",
                (self.episode_id,),
            ).fetchone()
        self.assertIn("Logline:", saved["head_producer"])
        self.assertEqual(saved["video_editor"], "Instruksi video_editor")
        self.assertIsNotNone(log)


    def test_worker_does_not_claim_tasks_outside_wib_window(self):
        from task_queue import enqueue_episode_tasks, list_episode_queue
        enqueue_episode_tasks(self.episode_id)
        token = self._csrf()
        with patch.object(studio_app, "is_production_window", return_value=False):
            with patch.object(studio_app.requests, "post") as api_call:
                response = self.client.post(
                    "/studio/queue/run-next",
                    data={"_csrf_token": token},
                )
        self.assertEqual(response.status_code, 302)
        api_call.assert_not_called()
        items = list_episode_queue(self.episode_id)
        self.assertTrue(all(item["status"] == "queued" for item in items))

    def test_worker_completes_one_text_task_inside_wib_window(self):
        from task_queue import enqueue_episode_tasks, list_episode_queue
        enqueue_episode_tasks(self.episode_id)

        class FakeResponse:
            def raise_for_status(self):
                return None
            def json(self):
                return {"content": [{
                    "type": "text",
                    "text": "Dokumen kerja divisi editor sudah tersusun dan cukup panjang untuk lolos validasi hasil agen.",
                }]}

        token = self._csrf()
        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"}):
            with patch.object(studio_app, "is_production_window", return_value=True):
                with patch.object(studio_app.requests, "post", return_value=FakeResponse()):
                    response = self.client.post(
                        "/studio/queue/run-next",
                        data={"_csrf_token": token},
                    )
        self.assertEqual(response.status_code, 302)
        items = list_episode_queue(self.episode_id)
        completed = [item for item in items if item["status"] == "completed"]
        self.assertEqual(len(completed), 1)

    def test_task_can_start_inside_wib_window(self):
        token = self._csrf()
        with patch.object(studio_app, "is_production_window", return_value=True):
            response = self.client.post(
                f"/studio/tasks/{self.task_id}",
                data={"_csrf_token": token, "status": "in_progress", "notes": ""},
            )
        self.assertEqual(response.status_code, 302)
        with studio_db.connect() as conn:
            task = conn.execute(
                "SELECT status FROM tasks WHERE id=?", (self.task_id,)
            ).fetchone()
        self.assertEqual(task["status"], "in_progress")


if __name__ == "__main__":
    unittest.main()
