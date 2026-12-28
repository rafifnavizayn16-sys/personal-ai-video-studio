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



def claim_next_task(worker_id="studio-web"):
    """Recover expired leases, then atomically claim one eligible task."""
    with connect() as conn:
        if DATABASE_URL:
            conn.execute(
                """UPDATE task_queue
                   SET status=CASE WHEN attempts < max_attempts THEN 'queued' ELSE 'failed' END,
                       last_error=CASE WHEN attempts < max_attempts
                           THEN 'Worker lease expired; task returned to queue.'
                           ELSE 'Worker lease expired after maximum attempts.' END,
                       locked_until=NULL, worker_id=NULL, updated_at=CURRENT_TIMESTAMP
                   WHERE status='running' AND locked_until<=CURRENT_TIMESTAMP"""
            )
            row = conn.execute(
                """UPDATE task_queue
                   SET status='running', attempts=attempts+1, worker_id=?,
                       locked_until=CURRENT_TIMESTAMP + INTERVAL '10 minutes',
                       updated_at=CURRENT_TIMESTAMP
                   WHERE id=(
                       SELECT candidate.id FROM task_queue AS candidate
                       WHERE candidate.status='queued'
                         AND candidate.available_at<=CURRENT_TIMESTAMP
                         AND (
                           candidate.role_key <> 'qc_inspector'
                           OR NOT EXISTS (
                             SELECT 1 FROM task_queue AS prerequisite
                             WHERE prerequisite.episode_id=candidate.episode_id
                               AND prerequisite.role_key <> 'qc_inspector'
                               AND prerequisite.status <> 'completed'
                           )
                         )
                       ORDER BY candidate.id LIMIT 1 FOR UPDATE SKIP LOCKED
                   )
                   RETURNING id,task_id,episode_id,role_key,attempts""",
                (worker_id,),
            ).fetchone()
        else:
            conn.execute(
                """UPDATE task_queue
                   SET status=CASE WHEN attempts < max_attempts THEN 'queued' ELSE 'failed' END,
                       last_error=CASE WHEN attempts < max_attempts
                           THEN 'Worker lease expired; task returned to queue.'
                           ELSE 'Worker lease expired after maximum attempts.' END,
                       locked_until=NULL, worker_id=NULL, updated_at=CURRENT_TIMESTAMP
                   WHERE status='running' AND locked_until IS NOT NULL
                     AND locked_until<=datetime('now')"""
            )
            row = conn.execute(
                """UPDATE task_queue
                   SET status='running', attempts=attempts+1, worker_id=?,
                       locked_until=datetime('now','+10 minutes'),
                       updated_at=CURRENT_TIMESTAMP
                   WHERE id=(
                       SELECT candidate.id FROM task_queue AS candidate
                       WHERE candidate.status='queued'
                         AND candidate.available_at<=CURRENT_TIMESTAMP
                         AND (
                           candidate.role_key <> 'qc_inspector'
                           OR NOT EXISTS (
                             SELECT 1 FROM task_queue AS prerequisite
                             WHERE prerequisite.episode_id=candidate.episode_id
                               AND prerequisite.role_key <> 'qc_inspector'
                               AND prerequisite.status <> 'completed'
                           )
                         )
                       ORDER BY candidate.id LIMIT 1
                   ) AND status='queued'
                   RETURNING id,task_id,episode_id,role_key,attempts""",
                (worker_id,),
            ).fetchone()
    return dict(row) if row else None


def finish_task(queue_id, result):
    with connect() as conn:
        conn.execute(
            """UPDATE task_queue SET status='completed',result=?,last_error='',
               locked_until=NULL,worker_id=NULL,updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND status='running'""",
            (result[:8000], queue_id),
        )


def fail_task(queue_id, error):
    with connect() as conn:
        conn.execute(
            """UPDATE task_queue SET status='failed',last_error=?,locked_until=NULL,
               worker_id=NULL,updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND status='running'""",
            ((error or "Worker gagal")[:1000], queue_id),
        )



def retry_failed_task(queue_id):
    with connect() as conn:
        cur = conn.execute(
            """UPDATE task_queue SET status='queued',last_error='',available_at=CURRENT_TIMESTAMP,
               updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND status='failed' AND attempts < max_attempts""",
            (queue_id,),
        )
        return cur.rowcount == 1
