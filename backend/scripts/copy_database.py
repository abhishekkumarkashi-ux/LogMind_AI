"""Verified online SQLite backup or restore into a new local file."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path


def copy_database(source: Path, target: Path):
    source = source.resolve(strict=True)
    target = target.resolve()
    if any(p.lower().startswith("onedrive") for p in target.parts):
        raise ValueError("Choose a destination outside OneDrive")
    target.parent.mkdir(parents=True, exist_ok=True)
    if any(Path(str(target) + ext).exists() for ext in ("-wal", "-shm", "-journal")):
        raise FileExistsError("Destination has SQLite side files")
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
        target.touch(exist_ok=False)
        try:
            with closing(sqlite3.connect(target)) as db:
                original.backup(db, pages=256)
                if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("Integrity check failed")
                if db.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("Foreign key check failed")
                if not db.execute("SELECT version_num FROM alembic_version").fetchone():
                    raise ValueError("Missing schema revision")
                db.execute("SELECT id FROM applications LIMIT 1")
        except BaseException:
            target.unlink(missing_ok=True)
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    copy_database(args.source, args.target)
    print("Copy verified. Protect this file as private account and log data.")
