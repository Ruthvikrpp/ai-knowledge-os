import os
import re
import uuid
from pathlib import Path

STORAGE_DIR = Path(os.getenv("STORAGE_DIR", str(Path(__file__).resolve().parents[2] / "storage")))


def save_file(content: bytes, filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if not re.fullmatch(r"\.[A-Za-z0-9]+", ext):
        ext = ".bin"
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    target = STORAGE_DIR / f"{uuid.uuid4().hex}{ext}"
    target.write_bytes(content)
    return str(target)


def delete_file(path: str) -> None:
    target = Path(path)
    try:
        resolved = target.resolve()
        storage_root = STORAGE_DIR.resolve()
        if storage_root not in resolved.parents:
            return
        resolved.unlink(missing_ok=True)
    except OSError:
        pass
