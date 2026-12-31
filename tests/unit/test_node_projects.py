from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.support import Machine, copy_fixture, evidence, find, install_node_package

from devsetup_doctor.core.models import Status


@pytest.fixture
def app(tmp_path: Path) -> Path:
    return copy_fixture("node-app", tmp_path / "app")


def edit(app: Path, **changes: object) -> None:
    path = app / "package.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), **changes}))


def install_all(app: Path) -> None:
    install_node_package(app, "react", "19.1.0")
    install_node_package(app, "react-dom", "19.1.0", peerDependencies={"react": "^19.1.0"})
    install_node_package(app, "typescript", "5.7.0")
    install_node_package(app, "vite", "7.1.0", engines={"node": "^20.19.0 || >=22.12.0"})


def test_detects_the_fixture(app: Path, machine: Machine, scan) -> None:
    machine.add_node("22.12.0")
    s = scan(app)
    assert s.project and s.project.name == "sample-web"
    assert s.project.types == ["TypeScript"]
    assert s.project.frameworks == ["React", "Vite"]
    assert s.project.package_managers == ["npm"]


def test_packages_never_installed(app: Path, machine: Machine, scan) -> None:
    machine.add_node("22.12.0")
    f = find(scan(app), "project.node.modules:missing")
    assert f.status == Status.FAILED and f.repair and f.repair.kind == "install_node_deps"


def test_healthy_project(app: Path, machine: Machine, scan) -> None:
    machine.add_node("22.12.0")
    install_all(app)
    s = scan(app)
    assert s.problems == [] and find(s, "project.node.lockfile").status == Status.PASSED


def test_missing_and_mismatched_packages(app: Path, machine: Machine, scan) -> None:
    machine.add_node("22.12.0")
    install_node_package(app, "react", "18.3.0")
    install_node_package(app, "react-dom", "19.1.0", peerDependencies={"react": "^19.1.0"})
    s = scan(app)
    assert {"typescript", "vite"} == set(evidence(find(s, "project.node.modules:missing")))
    assert "has 18.3.0" in evidence(find(s, "project.node.modules:version"))["react"]
    assert "react-dom" in evidence(find(s, "project.node.compatibility:peers"))


def test_optional_peers_are_ignored(app: Path, machine: Machine, scan) -> None:
    machine.add_node("22.12.0")
    install_all(app)
    path = app / "node_modules" / "vite" / "package.json"
    data = json.loads(path.read_text())
    data |= {
        "peerDependencies": {"sass": "*"},
        "peerDependenciesMeta": {"sass": {"optional": True}},
    }
    path.write_text(json.dumps(data))
    assert find(scan(app), "project.node.compatibility").status == Status.PASSED


def test_node_too_old_for_project_and_packages(app: Path, machine: Machine, scan) -> None:
    machine.add_node("18.20.0")
    install_all(app)
    s = scan(app)
    assert find(s, "project.node.version").status == Status.FAILED
    assert "vite" in evidence(find(s, "project.node.compatibility:engines"))


def test_compatible_node_from_a_version_manager_is_suggested(
    app: Path, machine: Machine, scan
) -> None:
    machine.add_node("18.20.0")
    (machine.home / ".nvm" / "versions" / "node" / "v22.12.0").mkdir(parents=True)
    f = find(scan(app), "project.node.version")
    assert f.repair and f.repair.kind == "switch_node" and f.repair.params["version"] == "22.12.0"


def test_node_missing(app: Path, scan) -> None:
    s = scan(app)
    assert find(s, "project.node.version").status == Status.FAILED
    assert find(s, "project.node.package_manager:installed").status == Status.FAILED


def test_conflicting_version_files(app: Path, machine: Machine, scan) -> None:
    machine.add_node("22.12.0")
    (app / ".nvmrc").write_text("v16\n")
    f = find(scan(app), "project.node.version_conflict")
    assert f.status == Status.FAILED and f.repair and f.repair.params["file"] == ".nvmrc"


@pytest.mark.parametrize("text", ["lts/*", "lts/jod", "node"])
def test_version_aliases_are_accepted(app: Path, machine: Machine, scan, text: str) -> None:
    machine.add_node("22.12.0")
    (app / ".nvmrc").write_text(text)
    assert find(scan(app), "project.config").status == Status.PASSED


def test_mixed_package_managers(app: Path, machine: Machine, scan) -> None:
    machine.add_node("22.12.0")
    (app / "yarn.lock").write_text("")
    assert find(scan(app), "project.node.package_manager:mixed").status == Status.WARNING


def test_declared_manager_is_not_installed(app: Path, machine: Machine, scan) -> None:
    machine.add_node("22.12.0")
    edit(app, packageManager="pnpm@9.1.0+sha512.abc")
    (app / "package-lock.json").unlink()
    f = find(scan(app), "project.node.package_manager:installed")
    assert f.status == Status.FAILED and "pnpm" in f.title


def test_lockfile_out_of_step(app: Path, machine: Machine, scan) -> None:
    machine.add_node("22.12.0")
    edit(app, dependencies={"react": "^18.0.0", "axios": "^1.0.0"})
    diff = evidence(find(scan(app), "project.node.lockfile"))
    assert set(diff) == {"react", "axios", "react-dom"}


def test_unverifiable_lockfile_is_skipped(app: Path, machine: Machine, scan) -> None:
    machine.add_node("22.12.0")
    (app / "package-lock.json").unlink()
    (app / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n")
    assert find(scan(app), "project.node.lockfile").status == Status.SKIPPED


def test_workspace_packages_are_not_reported_missing(app: Path, machine: Machine, scan) -> None:
    machine.add_node("22.12.0")
    child = app / "packages" / "ui"
    child.mkdir(parents=True)
    (child / "package.json").write_text('{"name": "ui", "dependencies": {"react": "*"}}')
    (app / "node_modules").mkdir()
    s = scan(child)
    assert not [f for f in s.findings if f.check_id == "project.node.modules" and f.is_problem]


def test_crafted_package_names_are_rejected(app: Path, machine: Machine, scan) -> None:
    machine.add_node("22.12.0")
    edit(app, dependencies={"../../../etc": "*", "a; rm -rf ~": "*"})
    assert find(scan(app), "project.config:package.json").status == Status.FAILED
