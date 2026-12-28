"""Persistent queue records. Execution is intentionally separate from enqueueing."""
from studio_db import DATABASE_URL, connect


def enqueue_episode_tasks(episode_id):
    """Queue all planned role tasks once; safe to call repeatedly."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, role_key FROM tasks WHERE episode_id=? ORDER BY id",
            (episode_id,),
        ).fetchall()
        inserted = 0
        for row in rows:
            if DATABASE_URL:
                cur = conn.execute(
                    """INSERT INTO task_queue(task_id,episode_id,role_key,status)
                       VALUES (?,?,?,'queued') ON CONFLICT(task_id) DO NOTHING""",
                    (row["id"], episode_id, row["role_key"]),
                )
            else:
                cur = conn.execute(
                    """INSERT OR IGNORE INTO task_queue(task_id,episode_id,role_key,status)
                       VALUES (?,?,?,'queued')""",
                    (row["id"], episode_id, row["role_key"]),
                )
            inserted += max(cur.rowcount, 0)
    return inserted


def queue_summary():
    """Return counts only; never imply queued work has already executed."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) AS count FROM task_queue GROUP BY status"
        ).fetchall()
    return {row["status"]: row["count"] for row in rows}


def list_episode_queue(episode_id):
    with connect() as conn:
        return conn.execute(
            """SELECT id, task_id, role_key, status, attempts, last_error, created_at
               FROM task_queue WHERE episode_id=? ORDER BY id""",
            (episode_id,),
        ).fetchall()
