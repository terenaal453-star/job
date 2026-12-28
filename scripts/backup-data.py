"""
Cross-platform JobPilot Backup & Restore Utility (Windows / Linux / macOS).
Uses SQLite's online backup API so backups are consistent even with WAL mode.

Usage:
  python scripts/backup-data.py backup [output_zip_path]
  python scripts/backup-data.py restore <backup_zip_path>
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = Path(os.getenv("JOBPILOT_DATA_DIR", str(ROOT / "backend"))).expanduser().resolve()


def backup(dest_arg: str | None = None) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = Path(dest_arg).expanduser().resolve() if dest_arg else (DEFAULT_DATA_DIR / "backups" / f"jobpilot_backup_{stamp}.zip")
    dest.parent.mkdir(parents=True, exist_ok=True)

    db_path = DEFAULT_DATA_DIR / "db.sqlite3"
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            if db_path.exists():
                snap = tmp_dir / "db.sqlite3"
                src = sqlite3.connect(str(db_path))
                dst = sqlite3.connect(str(snap))
                with dst:
                    src.backup(dst)
                dst.close()
                src.close()
                zf.write(snap, arcname="db.sqlite3")

            for folder_name in ("media", "exports"):
                folder = DEFAULT_DATA_DIR / folder_name
                if not folder.exists():
                    continue
                for fp in folder.rglob("*"):
                    if fp.is_file():
                        zf.write(fp, arcname=str(fp.relative_to(DEFAULT_DATA_DIR)))

    print(f"Backup created: {dest} ({dest.stat().st_size} bytes)")
    return dest


def restore(src_arg: str) -> None:
    src = Path(src_arg).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Backup archive not found: {src}")

    DEFAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(src, "r") as zf:
        for member in zf.namelist():
            norm = Path(member)
            if norm.is_absolute() or ".." in norm.parts:
                raise ValueError(f"Unsafe path in backup archive: {member}")
        with tempfile.TemporaryDirectory() as tmp:
            zf.extractall(tmp)
            tmp_dir = Path(tmp)
            if (tmp_dir / "db.sqlite3").exists():
                shutil.copy2(tmp_dir / "db.sqlite3", DEFAULT_DATA_DIR / "db.sqlite3")
            for folder_name in ("media", "exports"):
                extracted = tmp_dir / folder_name
                if extracted.exists():
                    target = DEFAULT_DATA_DIR / folder_name
                    target.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(extracted, target, dirs_exist_ok=True)
    print(f"Restore complete into: {DEFAULT_DATA_DIR}")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in {"backup", "restore"}:
        print(__doc__.strip())
        sys.exit(1)
    if sys.argv[1] == "backup":
        backup(sys.argv[2] if len(sys.argv) > 2 else None)
    else:
        if len(sys.argv) < 3:
            print("Provide the backup zip path to restore.")
            sys.exit(1)
        restore(sys.argv[2])
