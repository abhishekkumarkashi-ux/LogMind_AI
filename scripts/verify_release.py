"""Run the committed source in a disposable Windows checkout and empty data directory."""

import argparse
import io
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify(install):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    print("Checking", revision, flush=True)
    archive = subprocess.check_output(["git", "archive", "--format=zip", revision], cwd=ROOT)
    with tempfile.TemporaryDirectory(prefix="logmind-release-") as directory:
        # Vite resolves real paths. Expand Windows short TEMP aliases before invoking npm.
        root = Path(directory).resolve()
        zipfile.ZipFile(io.BytesIO(archive)).extractall(root)
        backend = root / "backend"
        env = {**os.environ, "LOGMIND_DATA_DIR": str(root / "data"), "PYTHONNOUSERSITE": "1"}
        env.pop("PYTHONPATH", None)
        python = sys.executable

        def run(*args, cwd=backend):
            subprocess.run(args, cwd=cwd, env=env, check=True)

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
        run(python, "-m", "alembic", "upgrade", "head")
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
    parser.add_argument(
        "--install",
        action="store_true",
        help="Install fresh backend and web dependencies. Uses existing ML runtime.",
    )
    verify(parser.parse_args().install)
