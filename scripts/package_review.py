"""Create a local, revision-pinned source bundle for an authorized reviewer."""

import hashlib
import io
import json
import subprocess
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = [
    ".github/workflows/ci.yml",
    "backend",
    "frontend",
    "sdk",
    "scripts",
    "docs",
    "README.md",
    "CHANGELOG.md",
    "PROJECT_STATUS.md",
    "REMEDIATION_REPORT.md",
    "DECISIONS.md",
    "kaggle_endurance_runner.py",
    "CURRENT_AUDIT.md",
    "KAGGLE_VALIDATION.md",
    "IMPLEMENTATION_PLAN.md",
    "KNOWN_ISSUES.md",
    "VALIDATION_REPORT.md",
    "TEST_REPORT.md",
    "LOW_MEMORY_SETUP.md",
    "MEMORY_AUDIT_REPORT.md",
    "PERFORMANCE_OPTIMIZATION_REPORT.md",
    "LOAD_TEST_RESULTS.md",
]
EXCLUDED_PARTS = {
    ".git",
    ".runtime",
    "__pycache__",
    "node_modules",
    "playwright-report",
    "test-results",
    "backups",
    "data",
    "dist",
    ".venv",
}


def safe_source(path):
    parts = PurePosixPath(path.lower()).parts
    return (
        not set(parts).intersection(EXCLUDED_PARTS)
        and not any(p.startswith(".env") and p != ".env.example" for p in parts)
        and not parts[-1].endswith((".log", ".pem", ".key", ".pfx", ".db", ".pyc", ".zip", ".har"))
        and ".sqlite" not in parts[-1]
    )


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main():
    revision = git("rev-parse", "HEAD").decode().strip()
    if git("status", "--porcelain", "--", *INCLUDE):
        raise SystemExit("Review inputs have local changes. Use a clean committed snapshot.")
    raw = git("archive", "--format=zip", revision, "--", *INCLUDE)
    hashes = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as bundle:
        for name in bundle.namelist():
            if not safe_source(name):
                raise SystemExit(f"Excluded path in tracked inputs: {name}")
            if not name.endswith("/"):
                hashes[name] = hashlib.sha256(bundle.read(name)).hexdigest()
    if (
        not {"docs/REVIEWER_HANDOFF.md", "VALIDATION_REPORT.md", "backend/app/main.py"}
        <= hashes.keys()
    ):
        raise SystemExit("Review inputs incomplete")
    folder = ROOT / "review"
    folder.mkdir(exist_ok=True)
    output = folder / f"LogMindAI-review-{revision[:12]}.zip"
    manifest = dict(
        revision=revision,
        archive=output.name,
        sha256=hashlib.sha256(raw).hexdigest(),
        entrypoint="docs/REVIEWER_HANDOFF.md",
        files=hashes,
    )
    output.write_bytes(raw)
    output.with_suffix(".json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(output.name, len(hashes), "files", manifest["sha256"])


if __name__ == "__main__":
    main()
