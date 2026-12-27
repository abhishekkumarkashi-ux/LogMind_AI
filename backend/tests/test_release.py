import hashlib
import json
import runpy
import shutil
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path

import pytest

verifier = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/verify_release.py"))


def bundle(root, *extra):
    archive = root / "review.zip"
    files = {}
    with zipfile.ZipFile(archive, "w") as output:
        for name in ("backend/app/main.py", *extra):
            output.writestr(name, b"pass")
            files[name] = hashlib.sha256(b"pass").hexdigest()
    manifest = archive.with_suffix(".json")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(dict(archive=archive.name, sha256=digest, files=files)))
    return manifest


def test_review_archive_integrity(tmp_path):
    manifest = bundle(tmp_path)
    archive = manifest.with_suffix(".zip")
    assert verifier["review_archive"](manifest)[1] == archive.read_bytes()
    archive.write_bytes(archive.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="checksum"):
        verifier["review_archive"](manifest)


def test_review_manifest_omits_file(tmp_path):
    manifest = bundle(tmp_path, "extra.py")
    metadata = json.loads(manifest.read_text())
    del metadata["files"]["extra.py"]
    manifest.write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="contents"):
        verifier["review_archive"](manifest)


@pytest.mark.parametrize("name", ["../outside", "C:/outside", "backend/app/MAIN.py", "aux.txt"])
def test_reject_ambiguous_paths(tmp_path, name):
    with pytest.raises(ValueError, match="Unsafe"):
        verifier["review_archive"](bundle(tmp_path, name))


def test_restore_from_post_backup_state_fails(tmp_path):
    source = tmp_path / "data/logmind.sqlite3"
    source.parent.mkdir()
    with closing(sqlite3.connect(source)) as db:
        db.executescript(
            "CREATE TABLE alembic_version(version_num);"
            "INSERT INTO alembic_version VALUES ('test');"
            "CREATE TABLE users"
            "(full_name,email,password_hash,role,is_active,created_at,updated_at);"
        )

    def always_copy_live_database(*args):
        destination = args[-1]
        destination.parent.mkdir()
        shutil.copyfile(source, destination)

    with pytest.raises(ValueError, match="differs"):
        verifier["recovery"](tmp_path, "python", always_copy_live_database)
