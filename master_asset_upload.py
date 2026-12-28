"""Safe storage helpers for Owner-uploaded master references."""
import os
import uuid
from pathlib import Path
from werkzeug.utils import secure_filename

MAX_BYTES = 50 * 1024 * 1024
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".txt", ".md", ".mp4", ".mov", ".webm", ".wav", ".mp3"}


def store_reference_upload(upload, storage_root, max_bytes=MAX_BYTES):
    """Stream an upload to a unique file, enforcing extension and size limits."""
    original = secure_filename(getattr(upload, "filename", "") or "")
    suffix = Path(original).suffix.lower()
    if not original or suffix not in ALLOWED_EXTENSIONS:
        raise ValueError("Format referensi tidak didukung.")
    root = Path(storage_root)
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink():
        raise ValueError("Direktori penyimpanan tidak boleh berupa symbolic link.")
    token = uuid.uuid4().hex
    final_path = root / f"{token}{suffix}"
    temp_path = root / f".{token}.upload"
    total = 0
    try:
        with temp_path.open("xb") as target:
            while True:
                chunk = upload.stream.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError("Ukuran file referensi melebihi batas.")
                target.write(chunk)
        if total == 0:
            raise ValueError("File referensi kosong.")
        os.replace(temp_path, final_path)
        return final_path, original, total
    except Exception:
        temp_path.unlink(missing_ok=True)
        final_path.unlink(missing_ok=True)
        raise
