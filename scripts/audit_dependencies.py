"""Query OSV for exact public package pins. Exit 0 clear, 1 findings, 2 incomplete."""

import argparse
import base64
import hashlib
import json
import re
import urllib.request
from datetime import UTC, datetime
from http.client import HTTPException
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = "https://api.osv.dev/v1/querybatch"
BATCH_SIZE = 500


def inventory(root):
    packages = set()
    for filename in ("constraints.txt", "requirements-ml.txt"):
        pins = (root / "backend" / filename).read_text(encoding="utf-8-sig")
        names = set()
        for line in pins.splitlines():
            pin = line.partition("#")[0].strip()
            if not pin:
                continue
            if not re.fullmatch(r"[\w.-]+==[\w.+-]+", pin, re.ASCII):
                raise ValueError(f"Unpinned requirement in {filename}")
            name, version = pin.split("==")
            name = re.sub(r"[-_.]+", "-", name.lower())
            if name in names:
                raise ValueError(f"Duplicate requirement in {filename}")
            names.add(name)
            packages.add(("PyPI", name, version))
        if not names:
            raise ValueError(f"Empty {filename}")
    lock = json.loads((root / "frontend/package-lock.json").read_text(encoding="utf-8"))
    entries = lock["packages"]
    if lock["lockfileVersion"] != 3 or "" not in entries or len(entries) < 2:
        raise ValueError("Missing or unsupported npm lock")
    for location, entry in entries.items():
        if not location:
            continue
        name = location.split("node_modules/")[-1]
        version = entry["version"]
        if not re.fullmatch(r"(?:@[\w.-]+/)?[\w.-]+", name, re.ASCII) or not re.fullmatch(
            r"[\w.+-]+", version, re.ASCII
        ):
            raise ValueError("Invalid npm name or version")
        if entry.get("inBundle") is True:
            # npm records some nested packages inside the parent's verified tarball.
            parent, _, _ = location.rpartition("/node_modules/")
            bundled = entries.get(parent, {}).get("bundleDependencies", [])
            if (
                not parent
                or not isinstance(bundled, list)
                or name not in bundled
                or entry.get("name", name) != name
                or "resolved" in entry
                or "integrity" in entry
            ):
                raise ValueError(f"Invalid bundled npm dependency {name}")
            packages.add(("npm", name, version))
            continue
        expected = f"https://registry.npmjs.org/{name}/-/{name.split('/')[-1]}-{version}.tgz"
        if entry["resolved"] != expected or entry.get("name", name) != name:
            raise ValueError(f"Unexpected npm source for {name}")
        algorithm, _, digest = entry["integrity"].partition("-")
        if algorithm != "sha512" or len(base64.b64decode(digest, validate=True)) != 64:
            raise ValueError(f"Invalid npm integrity metadata for {name}")
        packages.add(("npm", name, version))
    return sorted(packages)


def request(queries):
    payload = json.dumps({"queries": queries}).encode()
    req = urllib.request.Request(URL, data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


def scan(packages, send=request, *, findings=None):
    if findings is None:
        findings = []
    for start in range(0, len(packages), BATCH_SIZE):
        pending = [
            {"package": {"ecosystem": eco, "name": name}, "version": version}
            for eco, name, version in packages[start : start + BATCH_SIZE]
        ]
        for _ in range(10):
            response = send(pending)
            if not isinstance(response, dict) or response.keys() != {"results"}:
                raise ValueError("Unexpected OSV response")
            results = response["results"]
            if not isinstance(results, list) or len(results) != len(pending):
                raise ValueError("Incomplete OSV results")
            more = []
            for query, result in zip(pending, results, strict=True):
                if not isinstance(result, dict) or result.keys() - {"vulns", "next_page_token"}:
                    raise ValueError("Unexpected OSV result")
                vulns = result.get("vulns", [])
                if not isinstance(vulns, list):
                    raise ValueError("Invalid advisory list")
                for item in vulns:
                    if not isinstance(item["id"], str) or not item["id"].strip():
                        raise ValueError("Invalid advisory ID")
                    findings.append(
                        dict(**query["package"], version=query["version"], advisory=item["id"])
                    )
                token = result.get("next_page_token", "")
                if not isinstance(token, str):
                    raise ValueError("Invalid page token")
                if token:
                    more.append(dict(query, page_token=token))
            if not more:
                break
            pending = more
        else:
            raise ValueError("OSV pagination limit reached")
    return findings


def main(root=ROOT, send=request):
    report = {"timestamp": datetime.now(UTC).isoformat(), "source": URL}
    findings = []
    try:
        packages = inventory(root)
        report["packages"] = len(packages)
        report["inventory_sha256"] = hashlib.sha256(json.dumps(packages).encode()).hexdigest()
        scan(packages, send, findings=findings)
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError) as error:
        report.update(status="incomplete", error=str(error), partial_findings=findings)
        print(json.dumps(report, indent=2))
        return 2
    report.update(status="findings" if findings else "clear", findings=findings)
    print(json.dumps(report, indent=2))
    return int(bool(findings))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    raise SystemExit(main(parser.parse_args().root))
