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

    def test_qc_waits_until_all_other_episode_tasks_are_completed(self):
        enqueue_episode_tasks(self.episode_id)
        first = claim_next_task("test-worker")
        finish_task(first["id"], "Hasil divisi pertama cukup panjang untuk validasi.")
        second = claim_next_task("test-worker")
        finish_task(second["id"], "Hasil divisi kedua cukup panjang untuk validasi.")
        self.assertIsNone(claim_next_task("test-worker"))
        with studio_db.connect() as conn:
            conn.execute(
                "UPDATE task_queue SET status='completed',result=? WHERE episode_id=? AND role_key='video_editor'",
                ("Hasil video editor yang sudah selesai dan dapat ditinjau.", self.episode_id),
            )
        qc = claim_next_task("test-worker")
        self.assertIsNotNone(qc)
        self.assertEqual(qc["role_key"], "qc_inspector")

    def test_expired_worker_lease_is_recovered_and_retried(self):
        enqueue_episode_tasks(self.episode_id)
        claimed = claim_next_task("worker-that-stopped")
        with studio_db.connect() as conn:
            conn.execute(
                "UPDATE task_queue SET locked_until=datetime('now','-1 minute') WHERE id=?",
                (claimed["id"],),
            )
        recovered = claim_next_task("replacement-worker")
        self.assertEqual(recovered["id"], claimed["id"])
        self.assertEqual(recovered["attempts"], 2)

    def test_expired_lease_at_attempt_limit_is_failed(self):
        enqueue_episode_tasks(self.episode_id)
        claimed = claim_next_task("worker-that-stopped")
        with studio_db.connect() as conn:
            conn.execute(
                "UPDATE task_queue SET attempts=max_attempts,locked_until=datetime('now','-1 minute') WHERE id=?",
                (claimed["id"],),
            )
        claim_next_task("replacement-worker")
        with studio_db.connect() as conn:
            item = conn.execute(
                "SELECT status,last_error FROM task_queue WHERE id=?", (claimed["id"],)
            ).fetchone()
        self.assertEqual(item["status"], "failed")
        self.assertIn("maximum attempts", item["last_error"])

    def test_new_queue_items_are_not_claimed_or_marked_complete(self):
        enqueue_episode_tasks(self.episode_id)
        items = list_episode_queue(self.episode_id)
        self.assertTrue(all(item["status"] == "queued" for item in items))
        self.assertEqual(queue_summary(), {"queued": 3})


if __name__ == "__main__":
    unittest.main()
