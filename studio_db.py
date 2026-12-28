"""SQLite foundation for Personal AI Video Studio."""
import os
import sqlite3
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parent / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "studio.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations (
 version INTEGER PRIMARY KEY,
 applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS channels (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 slug TEXT NOT NULL UNIQUE,
 name TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'planned',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS characters (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 channel_id INTEGER REFERENCES channels(id),
 name TEXT NOT NULL,
 description TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(channel_id, name)
);
CREATE TABLE IF NOT EXISTS episodes (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 channel_id INTEGER NOT NULL REFERENCES channels(id),
 title TEXT NOT NULL,
 synopsis TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL DEFAULT 'proposal',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS tasks (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
 role_key TEXT NOT NULL,
 title TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending',
 output_path TEXT,
 notes TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS approvals (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
 stage TEXT NOT NULL,
 decision TEXT NOT NULL,
 decided_by TEXT NOT NULL,
 notes TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS activity_logs (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 actor TEXT NOT NULL,
 action TEXT NOT NULL,
 entity_type TEXT NOT NULL,
 entity_id INTEGER,
 details TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS master_assets (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 channel_id INTEGER REFERENCES channels(id),
 filename TEXT NOT NULL,
 storage_path TEXT NOT NULL,
 sha256 TEXT NOT NULL,
 version INTEGER NOT NULL,
 created_by TEXT NOT NULL DEFAULT 'owner',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(channel_id, filename, version)
);
CREATE TRIGGER IF NOT EXISTS master_assets_no_update
BEFORE UPDATE ON master_assets
BEGIN
 SELECT RAISE(ABORT, 'Master references are immutable; create a new version.');
END;
CREATE TRIGGER IF NOT EXISTS master_assets_no_delete
BEFORE DELETE ON master_assets
BEGIN
 SELECT RAISE(ABORT, 'Master references cannot be deleted.');
END;
CREATE INDEX IF NOT EXISTS idx_episodes_channel ON episodes(channel_id);
CREATE INDEX IF NOT EXISTS idx_tasks_episode ON tasks(episode_id);
CREATE INDEX IF NOT EXISTS idx_activity_created ON activity_logs(created_at);
"""

def connect():
 conn = sqlite3.connect(DB_PATH, timeout=15)
 conn.row_factory = sqlite3.Row
 conn.execute("PRAGMA foreign_keys = ON")
 conn.execute("PRAGMA journal_mode = WAL")
 return conn

def init_db():
 with connect() as conn:
  conn.executescript(SCHEMA)
  conn.execute("INSERT OR IGNORE INTO schema_migrations(version) VALUES (1)")
  conn.execute("INSERT OR IGNORE INTO channels(slug,name,status) VALUES ('makeup-story','Makeup Story','active')")
  conn.execute("INSERT OR IGNORE INTO channels(slug,name,status) VALUES ('sang-misteri','Sang Misteri','separate')")
  conn.execute("INSERT OR IGNORE INTO channels(slug,name,status) VALUES ('doctor-stories','Doctor Stories','planned')")
  channel = conn.execute("SELECT id FROM channels WHERE slug='makeup-story'").fetchone()
  for name in ('Razza','Tio','Tania'):
   conn.execute("INSERT OR IGNORE INTO characters(channel_id,name) VALUES (?,?)",(channel['id'],name))
