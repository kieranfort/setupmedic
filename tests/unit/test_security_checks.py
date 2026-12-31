from __future__ import annotations

import json
from pathlib import Path

from tests.support import Machine, copy_fixture, evidence, find, make_venv, result

from devsetup_doctor.core.models import Status

AUDIT = {
    "dependencies": [
        {"name": "jinja2", "version": "2.4.1", "vulns": [{"id": "PYSEC-2021-66"}]},
        {"name": "flask", "version": "3.0.0", "vulns": []},
    ]
}
OSV = {
    "results": [
        {
            "packages": [
                {
                    "package": {"name": "lodash", "version": "4.17.0"},
                    "vulnerabilities": [{"id": "GHSA-1"}],
                }
            ]
        }
    ]
}


def test_nothing_uses_the_network_by_default(tmp_path: Path, machine: Machine, scan) -> None:
    app = copy_fixture("node-app", tmp_path / "app")
    machine.add("osv-scanner", json.dumps(OSV))
    s = scan(app)
    assert find(s, "security.lockfiles").status == Status.SKIPPED and not s.network_used
    assert not [c for c in machine.runner.calls if "osv-scanner" in c[0]]


def test_missing_scanner_is_skipped(tmp_path: Path, scan) -> None:
    app = copy_fixture("node-app", tmp_path / "app")
    assert "isn't installed" in find(scan(app, network_checks=True), "security.lockfiles").title


def test_osv_results(tmp_path: Path, machine: Machine, scan) -> None:
    app = copy_fixture("node-app", tmp_path / "app")
    machine.add("osv-scanner", result(json.dumps(OSV), code=1))
    f = find(scan(app, network_checks=True), "security.lockfiles")
    assert f.status == Status.FAILED and "GHSA-1" in evidence(f)["lodash"]


def test_scanner_failure_is_not_a_pass(tmp_path: Path, machine: Machine, scan) -> None:
    app = copy_fixture("node-app", tmp_path / "app")
    machine.add("osv-scanner", result("", code=127))
    assert find(scan(app, network_checks=True), "security.lockfiles").status == Status.SKIPPED


def test_pip_audit_results(tmp_path: Path, machine: Machine, scan) -> None:
    app = copy_fixture("python-app", tmp_path / "app")
    make_venv(app)
    machine.add("pip-audit", result(json.dumps(AUDIT), code=1))
    f = find(scan(app, network_checks=True), "security.python_packages")
    assert f.status == Status.FAILED and list(evidence(f)) == ["jinja2"]
    call = next(c for c in machine.runner.calls if "pip-audit" in c[0])
    assert "--path" in call and "-r" not in call
