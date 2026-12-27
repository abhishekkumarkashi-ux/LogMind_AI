import base64
import json
import runpy
from pathlib import Path

import pytest

audit = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/audit_dependencies.py"))


@pytest.fixture
def project(tmp_path):
    (tmp_path / "backend").mkdir()
    (tmp_path / "frontend").mkdir()
    (tmp_path / "backend/constraints.txt").write_text("a_b==1.0")
    (tmp_path / "backend/requirements-ml.txt").write_text("ml==2.0")
    entry = {
        "version": "3.0.0",
        "optional": True,
        "integrity": "sha512-" + base64.b64encode(bytes(64)).decode(),
        "resolved": "https://registry.npmjs.org/@org/pkg/-/pkg-3.0.0.tgz",
    }
    packages = {"": {}, "node_modules/a/node_modules/@org/pkg": entry}
    (tmp_path / "frontend/package-lock.json").write_text(
        json.dumps({"lockfileVersion": 3, "packages": packages})
    )
    return tmp_path


def test_clean_and_optional_inventory(project):
    assert audit["inventory"](project) == [
        ("PyPI", "a-b", "1.0"),
        ("PyPI", "ml", "2.0"),
        ("npm", "@org/pkg", "3.0.0"),
    ]
    assert audit["main"](project, lambda queries: {"results": [{}] * len(queries)}) == 0


def test_paginated_finding(project, capsys):
    def send(queries):
        if len(queries) == 3:
            return {"results": [{}, {"next_page_token": "second"}, {}]}
        assert len(queries) == 1 and queries[0]["page_token"] == "second"
        return {"results": [{"vulns": [{"id": "EXAMPLE-1"}]}]}

    assert audit["main"](project, send) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "findings"
    assert report["findings"][0]["name"] == "ml"


@pytest.mark.parametrize("result", [None, {"error": "busy"}, {"vulns": [{}]}, {"vulns": None}])
def test_bad_result_fails_closed(project, result):
    assert audit["main"](project, lambda _: {"results": [{}, {}, result]}) == 2


def test_partial_scan(project, capsys):
    def send(queries):
        if len(queries) == 1:
            raise TimeoutError("timeout")
        return {"results": [{"vulns": [{"id": "EXAMPLE-2"}]}, {}, {"next_page_token": "x"}]}

    assert audit["main"](project, send) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["partial_findings"][0]["advisory"] == "EXAMPLE-2"
    assert report["status"] == "incomplete"


@pytest.mark.parametrize("bad", ["registry.npmjs.org", "sha512-"])
def test_invalid_lock_fails_before_network(project, bad):
    lock = project / "frontend/package-lock.json"
    lock.write_text(lock.read_text().replace(bad, "changed"))
    assert audit["main"](project, lambda _: pytest.fail("network access")) == 2


def test_short_batch_rejected(project):
    assert audit["main"](project, lambda _: {"results": [{}]}) == 2


def test_final_partial_batch_is_checked():
    sizes = []

    def send(queries):
        sizes.append(len(queries))
        return {"results": [{}] * len(queries)}

    count = audit["BATCH_SIZE"]
    assert audit["scan"]([("npm", f"pkg{i}", "1.0.0") for i in range(count + 1)], send) == []
    assert sizes == [count, 1]


def test_bundled_packages_require_declared_and_verified_parent(project):
    lock = project / "frontend/package-lock.json"
    data = json.loads(lock.read_text())
    packages = data["packages"]
    parent = "node_modules/a/node_modules/@org/pkg"
    packages[parent + "/node_modules/child"] = {"inBundle": True, "version": "1.2.3"}
    lock.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="bundled"):
        audit["inventory"](project)
    packages[parent]["bundleDependencies"] = ["child"]
    lock.write_text(json.dumps(data))
    assert ("npm", "child", "1.2.3") in audit["inventory"](project)
    packages[parent]["integrity"] = "sha512-AAAA"
    lock.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="integrity"):
        audit["inventory"](project)
