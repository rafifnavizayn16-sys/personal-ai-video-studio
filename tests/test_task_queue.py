import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import studio_db
from task_queue import enqueue_episode_tasks, list_episode_queue, queue_summary, claim_next_task, finish_task, fail_task, retry_failed_task


class TaskQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path_patch = patch.object(
            studio_db, "DB_PATH", Path(self.temp_dir.name) / "queue.sqlite3"
        )
        self.path_patch.start()
        studio_db.init_db()
        with studio_db.connect() as conn:
            channel = conn.execute(
                "SELECT id FROM channels WHERE slug='makeup-story'"
            ).fetchone()
            self.episode_id = conn.execute(
                "INSERT INTO episodes(channel_id,title) VALUES (?,?) RETURNING id",
                (channel["id"], "Queue test"),
            ).fetchone()["id"]
            conn.executemany(
                "INSERT INTO tasks(episode_id,role_key,title) VALUES (?,?,?)",
                [
                    (self.episode_id, "head_producer", "Head Producer"),
                    (self.episode_id, "video_editor", "Video Editor"),
                    (self.episode_id, "qc_inspector", "QC Inspector"),
                ],
            )

    def tearDown(self):
        self.path_patch.stop()
        self.temp_dir.cleanup()

    def test_enqueue_is_idempotent(self):
        self.assertEqual(enqueue_episode_tasks(self.episode_id), 3)
        self.assertEqual(enqueue_episode_tasks(self.episode_id), 0)
        self.assertEqual(len(list_episode_queue(self.episode_id)), 3)

    def test_worker_claims_one_task_and_saves_text_result(self):
        enqueue_episode_tasks(self.episode_id)
        claimed = claim_next_task("test-worker")
        self.assertIsNotNone(claimed)
        self.assertEqual(claimed["attempts"], 1)
        finish_task(claimed["id"], "Dokumen hasil agen yang cukup panjang untuk memenuhi validasi.")
        items = list_episode_queue(self.episode_id)
        completed = [item for item in items if item["status"] == "completed"]
        self.assertEqual(len(completed), 1)
        self.assertEqual(queue_summary()["queued"], 2)

    def test_failed_task_can_be_retried_within_attempt_limit(self):
        enqueue_episode_tasks(self.episode_id)
        claimed = claim_next_task("test-worker")
        fail_task(claimed["id"], "temporary failure")
        self.assertTrue(retry_failed_task(claimed["id"]))
        item = next(item for item in list_episode_queue(self.episode_id) if item["id"] == claimed["id"])
        self.assertEqual(item["status"], "queued")

    def test_new_queue_items_are_not_claimed_or_marked_complete(self):
        enqueue_episode_tasks(self.episode_id)
        items = list_episode_queue(self.episode_id)
        self.assertTrue(all(item["status"] == "queued" for item in items))
        self.assertEqual(queue_summary(), {"queued": 3})


if __name__ == "__main__":
    unittest.main()
