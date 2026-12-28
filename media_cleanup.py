"""Safe TTL cleanup for disposable local media on hosts without persistent object storage."""
import time
from pathlib import Path

UPLOAD_TTL_SECONDS = 24 * 60 * 60
OUTPUT_TTL_SECONDS = 7 * 24 * 60 * 60


def _remove_expired(directory, ttl_seconds, now):
    root = Path(directory).resolve()
    if not root.exists():
        return 0
    removed = 0
    for item in root.iterdir():
        # Only remove regular files directly inside the designated disposable folder.
        if item.is_symlink() or not item.is_file():
            continue
        try:
            if now - item.stat().st_mtime >= ttl_seconds:
                item.unlink()
                removed += 1
        except FileNotFoundError:
            continue
        except OSError:
            # A locked/in-use file is left for the next cleanup pass.
            continue
    return removed


def cleanup_media(upload_dir, output_dir, now=None):
    """Delete stale uploads after 24h and generated outputs after 7 days.

    This function never touches database records, master assets, or files outside
    the two explicitly supplied disposable directories.
    """
    current = time.time() if now is None else now
    return {
        "uploads_removed": _remove_expired(upload_dir, UPLOAD_TTL_SECONDS, current),
        "outputs_removed": _remove_expired(output_dir, OUTPUT_TTL_SECONDS, current),
    }
