"""Verify Git HEAD or a trusted review bundle in a disposable Windows directory."""

import argparse
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]


def review_archive(manifest):
    metadata = json.loads(manifest.read_text(encoding="utf-8"))
    path = manifest.with_suffix(".zip")
    if metadata["archive"] != path.name:
        raise ValueError("Manifest names a different archive")
    archive = path.read_bytes()
    digest = hashlib.sha256(archive).hexdigest()
    if digest != metadata["sha256"]:
        raise ValueError("Archive checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
        files = {}
        seen = set()
        for member in bundle.infolist():
            name = member.filename
            parts = name.removesuffix("/").split("/")
            if (
                any(
                    not part
                    or part.endswith((" ", "."))
                    or PureWindowsPath(part).is_reserved()
                    or any(c in part for c in '\\:*?"<>|')
                    for part in parts
                )
                or name.casefold() in seen
            ):
                raise ValueError("Unsafe or duplicate archive path")
            seen.add(name.casefold())
            if not member.is_dir():
                files[name] = hashlib.sha256(bundle.read(member)).hexdigest()
        if files != metadata["files"] or "backend/app/main.py" not in files:
            raise ValueError("Archive contents differ from manifest or lack the API")
    return digest, archive


def snapshot(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        (revision,) = db.execute("SELECT version_num FROM alembic_version").fetchall()
        digest = hashlib.sha256()
        for statement in db.iterdump():
            digest.update(statement.encode() + b"\n")
        return revision[0], digest.hexdigest()


def recovery(root, python, run):
    source = root / "data/logmind.sqlite3"
    backup = root / "backup/archive.sqlite3"
    restored = root / "restored/logmind.sqlite3"
    with closing(sqlite3.connect(source.as_uri() + "?mode=rw", uri=True)) as db:
        db.execute(
            "INSERT INTO users "
            "(full_name,email,password_hash,role,is_active,created_at,updated_at) "
            "VALUES ('Release probe','probe@example.invalid','disabled','viewer',0,"
            "CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"
        )
        db.commit()
        expected = snapshot(source)
        run(python, "-m", "scripts.copy_database", source, backup)
        db.execute("UPDATE users SET full_name='After backup' WHERE email='probe@example.invalid'")
        db.commit()
    if snapshot(source) == expected:
        raise ValueError("Recovery probe failed to change the source")
    run(python, "-m", "scripts.copy_database", backup, restored)
    if snapshot(backup) != expected or snapshot(restored) != expected:
        raise ValueError("Backup or restore differs from the pre-change database")
    print("Recovery passed, schema", expected[0], "SQL dump SHA-256", expected[1], flush=True)


def verify(install, manifest=None, advisories=False, recovery_only=False):
    if manifest:
        revision, archive = review_archive(manifest)
    else:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
        archive = subprocess.check_output(["git", "archive", "--format=zip", revision], cwd=ROOT)
    print("Checking", revision, flush=True)
    with tempfile.TemporaryDirectory(prefix="logmind-release-") as directory:
        # Vite resolves real paths. Expand Windows short TEMP aliases before invoking npm.
        root = Path(directory).resolve()
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            bundle.extractall(root)
        backend = root / "backend"
        env = {**os.environ, "LOGMIND_DATA_DIR": str(root / "data"), "PYTHONNOUSERSITE": "1"}
        env.pop("PYTHONPATH", None)
        python = sys.executable

        def run(*args, cwd=backend):
            subprocess.run(args, cwd=cwd, env=env, check=True)

        if advisories:
            result = subprocess.run(
                [python, ROOT / "scripts/audit_dependencies.py", "--root", root], env=env
            )
            if result.returncode:
                raise SystemExit(result.returncode)
        if install:
            run(python, "-m", "venv", str(root / "venv"))
            python = str(root / "venv/Scripts/python.exe")
            run(
                python,
                "-m",
                "pip",
                "install",
                "-q",
                "-r",
                "requirements-dev.txt",
                "-c",
                "constraints.txt",
                "--disable-pip-version-check",
            )
            run(python, "-m", "pip", "check")
        run(python, "-c", "from app.main import app; print(app.version)")
        run(python, "-m", "alembic", "upgrade", "head")
        initial = snapshot(root / "data/logmind.sqlite3")
        run(python, "-m", "alembic", "upgrade", "head")
        if snapshot(root / "data/logmind.sqlite3") != initial:
            raise ValueError("Repeated migration changed the database")
        print("Repeated migration preserved schema and data at", initial[0], flush=True)
        recovery(root, python, run)
        if recovery_only:
            print("Verified migration and recovery for", revision, flush=True)
            return
        run(python, "-m", "pytest", "-q", "--tb=short")
        run(python, "-m", "pytest", "-q", cwd=root / "sdk/python")
        if install:
            frontend = root / "frontend"
            run("npm.cmd", "ci", "--prefer-offline", "--no-audit", "--no-fund", cwd=frontend)
            run("npm.cmd", "run", "lint", cwd=frontend)
            run("npm.cmd", "test", cwd=frontend)
            run("npm.cmd", "run", "build", cwd=frontend)
    print("Verified", revision)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--install",
        action="store_true",
        help="Install fresh backend and web dependencies. Uses existing ML runtime.",
    )
    mode.add_argument(
        "--recovery-only",
        action="store_true",
        help="Check isolated migration and recovery without repeating the test suites.",
    )
    parser.add_argument("--manifest", type=Path, help="Trusted JSON manifest beside its review ZIP")
    parser.add_argument(
        "--advisories",
        action="store_true",
        help="Query OSV for locked package versions and stop on findings or incomplete checks.",
    )
    args = parser.parse_args()
    verify(args.install, args.manifest, args.advisories, args.recovery_only)
