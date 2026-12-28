"""Checksum and immutable-version helpers for Owner-managed master references."""
import hashlib
from pathlib import Path
from werkzeug.utils import secure_filename

from studio_db import DATABASE_URL, connect


def sha256_file(path, chunk_size=1024 * 1024):
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def register_master_asset(channel_id, file_path, original_filename, created_by="owner"):
    """Register an already-stored master file as a new immutable version."""
    supplied_path = Path(file_path)
    if supplied_path.is_symlink():
        raise ValueError("Referensi master tidak boleh berupa symbolic link.")
    path = supplied_path.resolve(strict=True)
    if not path.is_file():
        raise ValueError("Referensi master harus berupa file reguler.")
    filename = secure_filename(original_filename or path.name)
    if not filename:
        raise ValueError("Nama file referensi tidak valid.")
    checksum = sha256_file(path)
    with connect() as conn:
        if DATABASE_URL:
            row = conn.execute(
                "SELECT COALESCE(MAX(version),0) AS version FROM master_assets WHERE channel_id=%s AND filename=%s",
                (channel_id, filename),
            ).fetchone()
            version = int(row["version"]) + 1
            created = conn.execute(
                """INSERT INTO master_assets(channel_id,filename,storage_path,sha256,version,created_by)
                   VALUES (%s,%s,%s,%s,%s,%s) RETURNING id,version,sha256""",
                (channel_id, filename, str(path), checksum, version, created_by),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT COALESCE(MAX(version),0) AS version FROM master_assets WHERE channel_id=? AND filename=?",
                (channel_id, filename),
            ).fetchone()
            version = int(row["version"]) + 1
            cur = conn.execute(
                """INSERT INTO master_assets(channel_id,filename,storage_path,sha256,version,created_by)
                   VALUES (?,?,?,?,?,?)""",
                (channel_id, filename, str(path), checksum, version, created_by),
            )
            created = {"id": cur.lastrowid, "version": version, "sha256": checksum}
    return dict(created)
