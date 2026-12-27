"""Compare installed dependencies to the Windows project pins without network access."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check_python(python, pins):
    subprocess.run([python, "-m", "pip", "check"], check=True)
    installed = json.loads(
        subprocess.check_output(
            [
                python,
                "-c",
                "import importlib.metadata as m, json; "
                "print(json.dumps({d.name.lower().replace('_','-'): d.version "
                "for d in m.distributions()}))",
            ],
            text=True,
        )
    )
    errors = []
    count = 0
    for line in pins.read_text(encoding="utf-8-sig").splitlines():
        pin = line.partition("#")[0].strip()
        if not pin:
            continue
        name, version = pin.split("==")
        count += 1
        actual = installed.get(name.lower().replace("_", "-"))
        if actual != version:
            errors.append(f"{name}: expected {version}, found {actual or 'missing'}")
    print(f"{pins.name}: checked {count} pins")
    return errors


def check_frontend(folder):
    subprocess.run(
        ["npm.cmd", "ls", "--offline", "--all", "--json"],
        cwd=folder,
        stdout=subprocess.DEVNULL,
        check=True,
    )
    packages = json.loads((folder / "package-lock.json").read_text(encoding="utf-8"))[
        "packages"
    ]
    errors = []
    count = 0
    for location, package in packages.items():
        if not location:
            continue
        manifest = folder / location / "package.json"
        if not manifest.is_file() and package.get("optional"):
            continue
        if not manifest.is_file():
            errors.append(f"{location}: missing")
            continue
        count += 1
        actual = json.loads(manifest.read_text(encoding="utf-8"))["version"]
        if actual != package["version"]:
            errors.append(f"{location}: expected {package['version']}, found {actual}")
    print(f"package-lock.json: checked {count} installed versions")
    return errors


if __name__ == "__main__":
    ml = Path(sys.executable).parents[2] / "ml-venv/Scripts/python.exe"
    errors = check_python(sys.executable, ROOT / "backend/constraints.txt")
    errors += check_python(ml, ROOT / "backend/requirements-ml.txt")
    errors += check_frontend(ROOT / "frontend")
    if errors:
        raise SystemExit("\n".join(errors))
    print("Offline consistency checks passed. No vulnerability advisories queried.")
