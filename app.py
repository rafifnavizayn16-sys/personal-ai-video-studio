import os
import re
import uuid
import json
import hmac
import secrets
import subprocess
from studio_db import connect as db_connect, init_db
from work_schedule import is_production_window
from media_cleanup import cleanup_media
from media_registry import register_master_asset
from master_asset_upload import store_reference_upload
from agent_orchestrator import build_head_producer_prompt, parse_head_producer_plan, ROLE_KEYS, ROLE_LABELS
from task_queue import enqueue_episode_tasks, queue_summary, list_episode_queue, claim_next_task, finish_task, fail_task, retry_failed_task
from agent_worker import build_role_worker_prompt, validate_role_result
from pathlib import Path
from functools import wraps

import requests
from flask import Flask, request, redirect, url_for, session, send_from_directory, render_template_string, flash, abort
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
OUTPUT_DIR = DATA_DIR / "outputs"
for folder in (UPLOAD_DIR, OUTPUT_DIR):
    folder.mkdir(parents=True, exist_ok=True)

# Initialize persistent studio data on startup.
init_db()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    MAX_CONTENT_LENGTH=500 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "true").lower() == "true",
)

ALLOWED = {".mp4", ".mov", ".mkv", ".webm"}

PAGE = """
<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Personal AI Video Studio</title><style>
:root{color-scheme:dark;--bg:#090909;--panel:#151515;--gold:#d6b35b;--muted:#aaa}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#f4f4f4;font:15px system-ui, sans-serif}
main{max-width:850px;margin:34px auto;padding:0 18px}.top{display:flex;justify-content:space-between;align-items:center;gap:12px}
h1{font-size:25px;margin:0;color:var(--gold)}h2{font-size:18px;margin-top:0}
.panel{background:var(--panel);border:1px solid #333;border-radius:14px;padding:20px;margin:18px 0}
label{display:block;margin:14px 0 7px;color:#ddd}input,textarea{width:100%;padding:12px;border-radius:9px;border:1px solid #444;background:#090909;color:white}
textarea{min-height:125px;resize:vertical}button,.btn{display:inline-block;background:var(--gold);color:#17130a;border:0;border-radius:9px;padding:11px 16px;font-weight:700;text-decoration:none;cursor:pointer;margin-top:14px}
.secondary{background:#292929;color:#eee;border:1px solid #444}.muted{color:var(--muted);font-size:13px}.flash{padding:11px;border-radius:8px;background:#302819;margin:10px 0}
video{width:100%;max-height:520px;background:#000;border-radius:10px;margin-top:12px}.row{display:flex;gap:10px;flex-wrap:wrap}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#090909;padding:14px;border-radius:9px;color:#eee}
a{color:var(--gold)}.logout{font-size:13px}.hidden{display:none}
</style></head><body><main>
<div class="top"><div><h1>PERSONAL AI VIDEO STUDIO</h1><div class="muted">Claude + FFmpeg · private workspace</div></div>{% if logged %}<form method="post" action="{{ url_for('logout') }}" style="margin:0"><input type="hidden" name="_csrf_token" value="{{ logout_csrf }}"><button class="secondary logout" type="submit">Keluar</button></form>{% endif %}</div>
{% for message in get_flashed_messages() %}<div class="flash">{{ message }}</div>{% endfor %}
{{ body|safe }}
</main></body></html>
"""

def page(body, **kwargs):
    return render_template_string(PAGE, body=render_template_string(body, **kwargs), logged=session.get("logged_in", False), logout_csrf=csrf_token() if session.get("logged_in") else "")

def csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf():
    expected = session.get("_csrf_token", "")
    supplied = request.form.get("_csrf_token", "")
    if not expected or not supplied or not hmac.compare_digest(expected, supplied):
        abort(400, description="Permintaan tidak valid. Muat ulang halaman lalu coba lagi.")


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

@app.before_request
def scheduled_media_cleanup():
    # Render Free may sleep; run cleanup on startup/first request and periodically
    # while the service is awake. Files are restricted to the app media folders.
    import time
    now = time.time()
    last = app.config.get("_last_media_cleanup", 0)
    if now - last >= 6 * 60 * 60:
        cleanup_media(UPLOAD_DIR, OUTPUT_DIR)
        app.config["_last_media_cleanup"] = now


@app.get("/health")
def health():
    # Minimal public health response; never expose secrets or configuration.
    try:
        with db_connect() as conn:
            conn.execute("SELECT 1").fetchone()
        return {"status": "ok", "database": "ok", "production_window_open": is_production_window()}
    except Exception:
        app.logger.exception("Health check database failure")
        return {"status": "degraded", "database": "unavailable"}, 503


@app.get("/api/studio/overview")
@login_required
def studio_overview():
    """Authenticated, read-only API foundation for the dashboard."""
    with db_connect() as conn:
        channels = [dict(row) for row in conn.execute(
            "SELECT id, slug, name, status FROM channels ORDER BY id"
        )]
        characters = [dict(row) for row in conn.execute(
            """SELECT characters.id, characters.name, channels.slug AS channel
               FROM characters LEFT JOIN channels ON channels.id = characters.channel_id
               ORDER BY characters.id"""
        )]
        counts = {
            "episodes": conn.execute("SELECT COUNT(*) AS count FROM episodes").fetchone()["count"],
            "tasks": conn.execute("SELECT COUNT(*) AS count FROM tasks").fetchone()["count"],
            "approvals": conn.execute("SELECT COUNT(*) AS count FROM approvals").fetchone()["count"],
        }
    return {"channels": channels, "characters": characters, "counts": counts}


# Phase 03: real studio operations workspace.
WORKFLOW_TASKS = [
    ("head_producer", "Personal Assistant / Head Producer"),
    ("research_storyboard", "Research & Storyboard Artist"),
    ("character_designer", "Character Designer"),
    ("modeler_rigger", "3D Modeler & Rigger"),
    ("artist_motion", "3D Artist & Motion Designer"),
    ("lighting_render", "Lighting & Render Artist"),
    ("audio_voice", "Audio & Voice Specialist"),
    ("video_editor", "Video Editor"),
    ("qc_inspector", "QC Inspector"),
]


@app.get("/studio")
@login_required
def studio_board():
    with db_connect() as conn:
        episodes = [dict(row) for row in conn.execute(
            """SELECT episodes.*, channels.name AS channel_name,
                      (SELECT COUNT(*) AS count FROM tasks WHERE tasks.episode_id=episodes.id) AS task_count
               FROM episodes JOIN channels ON channels.id=episodes.channel_id
               ORDER BY episodes.updated_at DESC, episodes.id DESC"""
        )]
        tasks = [dict(row) for row in conn.execute(
            """SELECT tasks.*, episodes.title AS episode_title
               FROM tasks JOIN episodes ON episodes.id=tasks.episode_id
               ORDER BY tasks.episode_id DESC, tasks.id"""
        )]
        queue_items = [dict(row) for row in conn.execute(
            """SELECT task_queue.*, episodes.title AS episode_title
               FROM task_queue JOIN episodes ON episodes.id=task_queue.episode_id
               ORDER BY task_queue.id DESC LIMIT 60"""
        )]
    return page("""
    <section class="panel">
      <h2>Studio Operations Board</h2>
      <p class="muted">Episode, pembagian tugas, dan status tersimpan di database.</p>
      <form method="post" action="{{ url_for('create_episode') }}">
        <input type="hidden" name="_csrf_token" value="{{ csrf }}">
        <label>Judul episode / ide cerita</label><input name="title" maxlength="180" required>
        <label>Channel</label><select name="channel_slug" required>
          {% for c in channels %}<option value="{{ c.slug }}">{{ c.name }}</option>{% endfor %}
        </select>
        <label>Sinopsis / brief</label><textarea name="synopsis" maxlength="12000"></textarea>
        <button type="submit">Buat episode & susun task</button>
      </form>
    </section>
    <section class="panel"><h2>Episode aktif</h2>
      {% if episodes %}{% for e in episodes %}
        <article style="border-top:1px solid #333;padding:14px 0">
          <strong>{{ e.title }}</strong><div class="muted">{{ e.channel_name }} · {{ e.status }} · {{ e.task_count }} task</div>
          <p>{{ e.synopsis }}</p>
          <form method="post" action="{{ url_for('generate_episode_plan', episode_id=e.id) }}">
            <input type="hidden" name="_csrf_token" value="{{ csrf }}">
            <button type="submit">Minta Head Producer susun rencana AI</button>
          </form>
          <form method="post" action="{{ url_for('record_approval', episode_id=e.id) }}">
            <input type="hidden" name="_csrf_token" value="{{ csrf }}">
            <label>Catatan review Owner</label><input name="notes" maxlength="2000">
            <button name="decision" value="acc" type="submit">Catat ACC manual (Owner)</button>
            <button class="secondary" name="decision" value="revision" type="submit">Minta revisi (Owner)</button>
          </form>
        </article>
      {% endfor %}{% else %}<p class="muted">Belum ada episode. Buat episode pertama di atas.</p>{% endif %}
    </section>
    <section class="panel"><h2>Antrean produksi</h2>
      <p class="muted">Antrean tersimpan di database. Worker berjalan satu task per klik dan hanya pada jam produksi WIB. QC otomatis menunggu sampai delapan divisi lain selesai. Task worker yang terhenti dapat dipulihkan setelah lease 10 menit kedaluwarsa.</p>
      <p class="muted">Queued: {{ queue_counts.get('queued', 0) }} · Running: {{ queue_counts.get('running', 0) }} · Dokumen agen selesai: {{ queue_counts.get('completed', 0) }} · Gagal: {{ queue_counts.get('failed', 0) }}</p>
      <form method="post" action="{{ url_for('run_next_queued_task') }}">
        <input type="hidden" name="_csrf_token" value="{{ csrf }}">
        <button type="submit">Jalankan 1 task agen (dokumen teks)</button>
      </form>
      {% if queue_items %}{% for q in queue_items %}
        <article style="border-top:1px solid #333;padding:10px 0">
          <strong>{{ q.role_key }}</strong><div class="muted">{{ q.episode_title }} · {{ q.status }} · percobaan {{ q.attempts }}</div>
          {% if q.last_error %}<p class="muted">{{ q.last_error }}</p>{% endif %}
          {% if q.result %}<details><summary>Lihat dokumen hasil agen</summary><pre>{{ q.result }}</pre></details>{% endif %}
          {% if q.status == 'failed' and q.attempts < 3 %}
            <form method="post" action="{{ url_for('retry_queued_task', queue_id=q.id) }}">
              <input type="hidden" name="_csrf_token" value="{{ csrf }}">
              <button class="secondary" type="submit">Masukkan ulang antrean</button>
            </form>
          {% endif %}
        </article>
      {% endfor %}{% else %}<p class="muted">Belum ada task yang masuk antrean.</p>{% endif %}
    </section>
    <section class="panel"><h2>Task board</h2>
      {% if tasks %}{% for t in tasks %}
        <article style="border-top:1px solid #333;padding:12px 0">
          <strong>{{ t.title }}</strong><div class="muted">{{ t.episode_title }} · {{ t.status }}</div>
          {% if t.notes %}<p class="muted">{{ t.notes }}</p>{% endif %}
          <form method="post" action="{{ url_for('update_task', task_id=t.id) }}">
            <input type="hidden" name="_csrf_token" value="{{ csrf }}">
            <select name="status">
              {% for status in statuses %}<option value="{{ status }}" {% if t.status == status %}selected{% endif %}>{{ status }}</option>{% endfor %}
            </select>
            <input name="notes" maxlength="2000" placeholder="Catatan progres (opsional)">
            <button type="submit">Simpan status</button>
          </form>
        </article>
      {% endfor %}{% else %}<p class="muted">Task akan muncul setelah episode dibuat.</p>{% endif %}
    </section>
    <p><a href="{{ url_for('master_references') }}">Kelola Master References</a> · <a href="{{ url_for('home') }}">Kembali ke workspace upload</a></p>
    """, csrf=csrf_token(), episodes=episodes, tasks=tasks, queue_items=queue_items,
       queue_counts=queue_summary(), channels=[dict(row) for row in db_channels()],
       statuses=["pending","in_progress","blocked","completed"])
 

def db_channels():
    with db_connect() as conn:
        return conn.execute("SELECT slug,name FROM channels ORDER BY id").fetchall()


@app.post("/studio/episodes")
@login_required
def create_episode():
    validate_csrf()
    title = request.form.get("title", "").strip()
    synopsis = request.form.get("synopsis", "").strip()
    slug = request.form.get("channel_slug", "")
    if not title or len(title) > 180 or len(synopsis) > 12000:
        abort(400, description="Judul atau sinopsis tidak valid.")
    with db_connect() as conn:
        channel = conn.execute("SELECT id FROM channels WHERE slug=?", (slug,)).fetchone()
        if not channel:
            abort(400, description="Channel tidak ditemukan.")
        cur = conn.execute(
            "INSERT INTO episodes(channel_id,title,synopsis,status) VALUES (?,?,?,'proposal') RETURNING id",
            (channel["id"], title, synopsis),
        )
        episode_id = cur.fetchone()["id"]
        conn.executemany(
            "INSERT INTO tasks(episode_id,role_key,title,status) VALUES (?,?,?,'pending')",
            [(episode_id, key, role) for key, role in WORKFLOW_TASKS],
        )
        conn.execute(
            "INSERT INTO activity_logs(actor,action,entity_type,entity_id,details) VALUES ('owner','episode_created','episode',?,?)",
            (episode_id, title),
        )
    flash("Episode dibuat dan 9 task awal berhasil disusun.")
    return redirect(url_for("studio_board"))


@app.post("/studio/episodes/<int:episode_id>/generate-plan")
@login_required
def generate_episode_plan(episode_id):
    validate_csrf()
    if not is_production_window():
        flash("Studio sedang di luar jam produksi. Rencana AI dapat dimulai kembali pukul 19.00 WIB.")
        return redirect(url_for("studio_board"))

    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        flash("Head Producer belum tersambung: atur ANTHROPIC_API_KEY di hosting.")
        return redirect(url_for("studio_board"))

    with db_connect() as conn:
        episode = conn.execute(
            """SELECT episodes.id, episodes.title, episodes.synopsis, channels.name AS channel_name
               FROM episodes JOIN channels ON channels.id=episodes.channel_id
               WHERE episodes.id=?""",
            (episode_id,),
        ).fetchone()
        if not episode:
            abort(404)
        task_rows = conn.execute(
            "SELECT role_key FROM tasks WHERE episode_id=?",
            (episode_id,),
        ).fetchall()
        available_roles = {row["role_key"] for row in task_rows}
        if not set(ROLE_KEYS).issubset(available_roles):
            flash("Struktur task episode belum lengkap. Periksa sembilan divisi terlebih dahulu.")
            return redirect(url_for("studio_board"))

    prompt = build_head_producer_prompt(
        episode["channel_name"], episode["title"], episode["synopsis"]
    )
    try:
        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": os.getenv("CLAUDE_MODEL", "claude-haiku-5-5"),
                "max_tokens": 2200,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=60,
        )
        response.raise_for_status()
        payload = response.json()
        model_text = "\n".join(
            part.get("text", "") for part in payload.get("content", [])
            if part.get("type") == "text"
        )
        plan = parse_head_producer_plan(model_text)
    except requests.RequestException:
        app.logger.exception("Head Producer API request failed")
        flash("Head Producer gagal dihubungi. Periksa koneksi API dan coba lagi pada jam produksi.")
        return redirect(url_for("studio_board"))
    except (ValueError, KeyError, TypeError):
        app.logger.exception("Head Producer returned an invalid plan")
        flash("Rencana Head Producer tidak lolos validasi. Tidak ada task yang diubah.")
        return redirect(url_for("studio_board"))

    with db_connect() as conn:
        for role_key in ROLE_KEYS:
            conn.execute(
                "UPDATE tasks SET notes=?,updated_at=CURRENT_TIMESTAMP WHERE episode_id=? AND role_key=?",
                (plan["tasks"][role_key], episode_id, role_key),
            )
        producer_notes = (
            "Logline: " + plan["episode_logline"]
            + "\nArahan: " + plan["creative_direction"]
            + "\nPertanyaan Owner: " + ("; ".join(plan["owner_questions"]) or "Tidak ada")
            + "\nDependensi belum tersedia: " + ("; ".join(plan["blocked_capabilities"]) or "Tidak ada")
        )
        conn.execute(
            "UPDATE tasks SET notes=? ,updated_at=CURRENT_TIMESTAMP WHERE episode_id=? AND role_key='head_producer'",
            (producer_notes, episode_id),
        )
        conn.execute(
            "INSERT INTO activity_logs(actor,action,entity_type,entity_id,details) VALUES ('head_producer','plan_generated','episode',?,?)",
            (episode_id, "Rencana AI dibuat; seluruh task tetap menunggu eksekusi dan review."),
        )
    queued_count = enqueue_episode_tasks(episode_id)
    flash(f"Rencana Head Producer tersimpan. {queued_count} task masuk antrean untuk worker. Antrean belum dieksekusi dan belum menghasilkan video atau aset.")
    return redirect(url_for("studio_board"))


@app.post("/studio/queue/<int:queue_id>/retry")
@login_required
def retry_queued_task(queue_id):
    validate_csrf()
    if not is_production_window():
        flash("Pengaturan antrean tersedia saat jam produksi 19.00–10.00 WIB.")
        return redirect(url_for("studio_board"))
    if retry_failed_task(queue_id):
        flash("Task dimasukkan kembali ke antrean.")
    else:
        flash("Task tidak dapat dicoba ulang: mungkin bukan gagal atau batas percobaan sudah tercapai.")
    return redirect(url_for("studio_board"))


@app.post("/studio/queue/run-next")
@login_required
def run_next_queued_task():
    validate_csrf()
    if not is_production_window():
        flash("Worker berhenti di luar jam produksi WIB. Coba lagi pada pukul 19.00–10.00.")
        return redirect(url_for("studio_board"))
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        flash("Worker belum tersambung: atur ANTHROPIC_API_KEY di hosting.")
        return redirect(url_for("studio_board"))

    claimed = claim_next_task()
    if not claimed:
        flash("Tidak ada task antrean yang siap dijalankan.")
        return redirect(url_for("studio_board"))

    with db_connect() as conn:
        task = conn.execute(
            """SELECT tasks.id, tasks.notes, episodes.title AS episode_title
               FROM tasks JOIN episodes ON episodes.id=tasks.episode_id
               WHERE tasks.id=?""",
            (claimed["task_id"],),
        ).fetchone()
        prior = [dict(row) for row in conn.execute(
            """SELECT task_queue.role_key, task_queue.result
               FROM task_queue WHERE episode_id=? AND status='completed'
               ORDER BY id""",
            (claimed["episode_id"],),
        ).fetchall()]

    try:
        prompt = build_role_worker_prompt(
            claimed["role_key"], task["episode_title"], task["notes"], prior
        )
        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": os.getenv("CLAUDE_MODEL", "claude-haiku-5-5"),
                "max_tokens": 1800,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=90,
        )
        response.raise_for_status()
        payload = response.json()
        model_text = "\n".join(
            part.get("text", "") for part in payload.get("content", [])
            if part.get("type") == "text"
        )
        result = validate_role_result(model_text)
        finish_task(claimed["id"], result)
        with db_connect() as conn:
            conn.execute(
                "INSERT INTO activity_logs(actor,action,entity_type,entity_id,details) VALUES (?,?,?,?,?)",
                (claimed["role_key"], "agent_document_created", "task", claimed["task_id"],
                 "Dokumen teks agen tersimpan; produksi media fisik/3D tetap memerlukan alat khusus dan review."),
            )
        flash(f"Agen {claimed['role_key']} menyelesaikan dokumen teks. Periksa hasilnya di antrean.")
    except (requests.RequestException, ValueError, KeyError, TypeError):
        app.logger.exception("Role agent task failed")
        fail_task(claimed["id"], "Worker gagal menghasilkan dokumen valid. Coba buat ulang task setelah memeriksa API.")
        flash("Worker gagal. Task ditandai gagal dan detail teknis disimpan di log server.")
    return redirect(url_for("studio_board"))


@app.post("/studio/tasks/<int:task_id>")
@login_required
def update_task(task_id):
    validate_csrf()
    status = request.form.get("status", "")
    notes = request.form.get("notes", "").strip()
    if status not in {"pending","in_progress","blocked","completed"} or len(notes) > 2000:
        abort(400, description="Status atau catatan tidak valid.")
    # Owner may prepare and review tasks at any time, but starting production
    # work is restricted to the studio's WIB operating window.
    if status == "in_progress" and not is_production_window():
        flash("Studio sedang di luar jam produksi. Task tidak dapat dimulai sebelum pukul 19.00 WIB.")
        return redirect(url_for("studio_board"))
    with db_connect() as conn:
        task = conn.execute("SELECT id,episode_id FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not task:
            abort(404)
        conn.execute(
            "UPDATE tasks SET status=?,notes=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (status, notes, task_id),
        )
        conn.execute(
            "UPDATE episodes SET updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (task["episode_id"],),
        )
        conn.execute(
            "INSERT INTO activity_logs(actor,action,entity_type,entity_id,details) VALUES ('owner','task_status_changed','task',?,?)",
            (task_id, status),
        )
    flash("Status task tersimpan.")
    return redirect(url_for("studio_board"))


@app.post("/studio/episodes/<int:episode_id>/approval")
@login_required
def record_approval(episode_id):
    validate_csrf()
    decision = request.form.get("decision", "")
    notes = request.form.get("notes", "").strip()
    if decision not in {"acc","revision"} or len(notes) > 2000:
        abort(400, description="Keputusan tidak valid.")
    with db_connect() as conn:
        episode = conn.execute("SELECT id FROM episodes WHERE id=?", (episode_id,)).fetchone()
        if not episode:
            abort(404)
        conn.execute(
            "INSERT INTO approvals(episode_id,stage,decision,decided_by,notes) VALUES (?,'owner_manual_review',?,'owner',?)",
            (episode_id, decision, notes),
        )
        new_status = "owner_manual_acc" if decision == "acc" else "revision_requested"
        conn.execute("UPDATE episodes SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                     (new_status, episode_id))
        conn.execute(
            "INSERT INTO activity_logs(actor,action,entity_type,entity_id,details) VALUES ('owner','approval_recorded','episode',?,?)",
            (episode_id, decision),
        )
    flash("Review Owner tersimpan. Ini bukan ACC otomatis dari AI Head Producer atau persetujuan publikasi.")
    return redirect(url_for("studio_board"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        validate_csrf()
        expected = os.getenv("APP_PASSWORD")
        if not expected:
            flash("Admin belum mengatur APP_PASSWORD di environment variables.")
        elif hmac.compare_digest(request.form.get("password", ""), expected):
            session.clear()
            session["logged_in"] = True
            return redirect(url_for("home"))
        else:
            flash("Password tidak cocok.")
    return page("""
    <section class="panel"><h2>Masuk ke workspace</h2>
    <form method="post"><input type="hidden" name="_csrf_token" value="{{ csrf }}"><label>Password aplikasi</label><input type="password" name="password" required autocomplete="current-password">
    <button type="submit">Masuk</button></form><p class="muted">Akses pribadi. Tidak ada pendaftaran publik.</p></section>
    """, csrf=csrf_token())

@app.post("/logout")
@login_required
def logout():
    validate_csrf()
    session.clear()
    return redirect(url_for("login"))

def call_claude(brief, filename):
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        return "Claude belum tersambung. Tambahkan ANTHROPIC_API_KEY di environment variables hosting."
    prompt = f"""Kamu asisten editor video. Analisis brief campaign berikut dan buat checklist kerja yang jelas.
Jangan mengarang isi visual video karena kamu belum melihat videonya. Kamu hanya tahu nama file.
Brief campaign/SOP:
{brief}

Nama file video: {filename}

Balas dalam Bahasa Indonesia dengan: ringkasan tujuan, checklist wajib, ide caption singkat, saran hashtag yang relevan, dan hal yang harus dicek manual sebelum approval."""
    try:
        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": os.getenv("CLAUDE_MODEL", "claude-haiku-5-5"), "max_tokens": 900,
                  "messages": [{"role": "user", "content": prompt}]},
            timeout=45,
        )
        response.raise_for_status()
        data = response.json()
        return "\n".join(part.get("text", "") for part in data.get("content", []) if part.get("type") == "text") or "Claude tidak mengembalikan teks."
    except requests.RequestException as exc:
        return f"Gagal menghubungi Claude API: {exc}"

@app.route("/", methods=["GET", "POST"])
@login_required
def home():
    result = None
    if request.method == "POST":
        validate_csrf()
        upload = request.files.get("video")
        brief = request.form.get("brief", "").strip()
        if not upload or not upload.filename:
            flash("Pilih file video terlebih dahulu.")
        elif Path(upload.filename).suffix.lower() not in ALLOWED:
            flash("Format belum didukung. Gunakan MP4, MOV, MKV, atau WEBM.")
        elif not brief:
            flash("Isi brief campaign atau SOP terlebih dahulu.")
        else:
            original = secure_filename(upload.filename) or "video"
            token = uuid.uuid4().hex
            source = UPLOAD_DIR / f"{token}_{original}"
            output_name = f"{token}_vertical.mp4"
            output = OUTPUT_DIR / output_name
            upload.save(source)
            analysis = call_claude(brief[:12000], original)
            command = [
                "ffmpeg", "-y", "-i", str(source), "-vf",
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(output)
            ]
            try:
                proc = subprocess.run(command, capture_output=True, text=True, timeout=900)
                if proc.returncode != 0:
                    flash("FFmpeg gagal memproses video. Pastikan file tidak rusak dan codec didukung.")
                    result = {"analysis": analysis}
                else:
                    result = {"analysis": analysis, "video": output_name}
            except FileNotFoundError:
                flash("FFmpeg belum tersedia di server.")
                result = {"analysis": analysis}
            except subprocess.TimeoutExpired:
                flash("Proses video melewati batas waktu. Coba file yang lebih pendek.")
                result = {"analysis": analysis}
            finally:
                try:
                    source.unlink(missing_ok=True)
                except OSError:
                    pass
    return page("""
    <section class="panel"><h2>1. Masukkan bahan campaign</h2>
    <form method="post" enctype="multipart/form-data"><input type="hidden" name="_csrf_token" value="{{ csrf }}">
      <label>Brief campaign / SOP</label><textarea name="brief" required placeholder="Tempel arahan campaign, aturan edit, caption, dan ketentuan lainnya..."></textarea>
      <label>Video mentah</label><input type="file" name="video" accept="video/mp4,video/quicktime,video/x-matroska,video/webm" required>
      <p class="muted">Maksimal 500 MB. Video akan diubah ke format vertikal 9:16 (1080 × 1920).</p>
      <button type="submit">Analisis & proses video</button>
    </form></section>
    {% if result %}<section class="panel"><h2>2. Hasil analisis Claude</h2><pre>{{ result.analysis }}</pre>
    {% if result.video %}<h2>3. Preview hasil FFmpeg</h2><video controls playsinline src="{{ url_for('media', filename=result.video) }}"></video>
    <div class="row"><a class="btn" href="{{ url_for('download', filename=result.video) }}">Unduh video</a>
    <span class="muted">Periksa hasil secara manual sebelum digunakan atau diunggah.</span></div>{% endif %}</section>{% endif %}
    <section class="panel"><h2>Studio Operations</h2><p class="muted">Kelola episode, pembagian task, status kerja, dan catatan review Owner.</p><a class="btn" href="{{ url_for('studio_board') }}">Buka Studio Operations Board</a></section>
    <section class="panel"><h2>Alur kerja</h2><p class="muted">Upload brief + video → Claude membuat checklist dari brief → FFmpeg membuat versi 9:16 → kamu preview dan memutuskan sendiri apakah sudah layak. Aplikasi ini belum menilai isi visual, memilih momen terbaik, atau mengunggah ke Instagram.</p></section>
    """, result=result, csrf=csrf_token())

@app.get("/media/<path:filename>")
@login_required
def media(filename):
    if not re.fullmatch(r"[a-f0-9]{32}_vertical\.mp4", filename):
        return "Not found", 404
    return send_from_directory(OUTPUT_DIR, filename, mimetype="video/mp4", as_attachment=False)

@app.get("/download/<path:filename>")
@login_required
def download(filename):
    if not re.fullmatch(r"[a-f0-9]{32}_vertical\.mp4", filename):
        return "Not found", 404
    return send_from_directory(OUTPUT_DIR, filename, as_attachment=True)

@app.errorhandler(413)
def too_large(_error):
    return "File terlalu besar. Batas upload 500 MB.", 413

MASTER_ASSET_DIR = DATA_DIR / "master_assets"

@app.route("/studio/references", methods=["GET", "POST"])
@login_required
def master_references():
    if request.method == "POST":
        validate_csrf()
        upload = request.files.get("reference")
        slug = request.form.get("channel_slug", "").strip()
        with db_connect() as conn:
            channel = conn.execute("SELECT id FROM channels WHERE slug=?", (slug,)).fetchone()
        if not upload or not upload.filename or not channel:
            abort(400, description="File atau channel tidak valid.")
        path = None
        registered = False
        try:
            path, original, size = store_reference_upload(upload, MASTER_ASSET_DIR)
            item = register_master_asset(channel["id"], path, original, created_by="owner")
            registered = True
            with db_connect() as conn:
                conn.execute(
                    "INSERT INTO activity_logs(actor,action,entity_type,entity_id,details) VALUES ('owner','master_reference_uploaded','master_asset',?,?)",
                    (item["id"], f"{slug}:{original}:v{item['version']}:{item['sha256']}"),
                )
            flash(f"Referensi tersimpan sebagai versi {item['version']} ({size} byte).")
        except ValueError as exc:
            if path and not registered:
                path.unlink(missing_ok=True)
            flash(str(exc))
        except Exception:
            if path and not registered:
                path.unlink(missing_ok=True)
            app.logger.exception("Master reference upload failed")
            flash("Upload gagal. File yang sudah terdaftar dipertahankan; periksa log audit.")
        return redirect(url_for("master_references"))
    with db_connect() as conn:
        channels = [dict(row) for row in conn.execute("SELECT id,slug,name FROM channels ORDER BY id")]
        assets = [dict(row) for row in conn.execute(
            "SELECT master_assets.id,master_assets.filename,master_assets.version,master_assets.sha256,master_assets.created_at,channels.name AS channel_name FROM master_assets LEFT JOIN channels ON channels.id=master_assets.channel_id ORDER BY master_assets.id DESC LIMIT 100"
        )]
    body = """
    <section class="panel"><h2>Master References — Owner</h2>
    <p class="muted">Upload khusus Owner. File master bersifat immutable; upload ulang membuat versi baru.</p>
    <form method="post" enctype="multipart/form-data">
    <input type="hidden" name="_csrf_token" value="{{ csrf }}">
    <label>Channel</label><select name="channel_slug" required>{% for c in channels %}<option value="{{ c.slug }}">{{ c.name }}</option>{% endfor %}</select>
    <label>File referensi (maks. 50 MB)</label><input type="file" name="reference" accept=".png,.jpg,.jpeg,.webp,.pdf,.txt,.md,.mp4,.mov,.webm,.wav,.mp3" required>
    <p class="muted">Format gambar, PDF, teks, video, dan audio. File tidak masuk ke GitHub.</p><button type="submit">Simpan referensi master</button></form></section>
    <section class="panel"><h2>Riwayat referensi</h2>{% for a in assets %}
    <article style="border-top:1px solid #333;padding:12px 0"><strong>{{ a.filename }}</strong>
    <div class="muted">{{ a.channel_name or 'Channel tidak diketahui' }} · v{{ a.version }} · {{ a.created_at }}</div>
    <div class="muted">SHA-256: {{ a.sha256 }}</div></article>{% else %}<p class="muted">Belum ada referensi.</p>{% endfor %}</section>
    <p><a href="{{ url_for('studio_board') }}">Kembali ke Studio Operations</a></p>
    """
    return page(body, csrf=csrf_token(), channels=channels, assets=assets)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "10000")))
