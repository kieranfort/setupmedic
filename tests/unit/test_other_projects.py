from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from tests.support import Machine, copy_fixture, evidence, find

from devsetup_doctor.core.models import Severity, Status
from devsetup_doctor.project.detector import inspect_project
from devsetup_doctor.project.files import ProjectFiles, UnsafeFile, is_env_file


def test_malformed_files_are_reported_with_their_location(tmp_path: Path, scan) -> None:
    app = copy_fixture("malformed", tmp_path / "app")
    s = scan(app)
    assert "line 3" in find(s, "project.config:package.json").description
    assert "TOML" in find(s, "project.config:pyproject.toml").description
    f = find(s, "project.config:requirements.txt")
    assert "line 2" in f.description and "!!not" not in f.model_dump_json()


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("package.json", b"[]"),
        ("package.json", b"\xff\xfe\x00"),
        ("package.json", b'{"dependencies": []}'),
        ("package.json", b"[" * 100_000),
        ("pyproject.toml", b"[project]\ndependencies = 'flask'"),
        ("pyproject.toml", b"[project]\nrequires-python = 'banana'"),
        ("setup.py", b"def ("),
        ("setup.cfg", b"no section"),
        (".python-version", b"whatever"),
        ("global.json", b"{"),
        ("Cargo.toml", b"= ="),
        ("uv.lock", b"= ="),
    ],
)
def test_invalid_files_never_stop_a_scan(tmp_path: Path, scan, name: str, content: bytes) -> None:
    (tmp_path / name).write_bytes(content)
    s = scan(tmp_path)
    assert find(s, f"project.config:{name}").status == Status.FAILED
    assert not [f for f in s.findings if "Internal error" in evidence(f)]


def test_unrecognised_folder_points_to_projects_inside(tmp_path: Path, scan) -> None:
    copy_fixture("node-app", tmp_path / "frontend")
    f = find(scan(tmp_path), "project.detected")
    assert f.status == Status.WARNING and f.evidence[0].value == "frontend"


def test_large_and_ignored_folders_are_not_walked(tmp_path: Path) -> None:
    (tmp_path / ".gitignore").write_text("generated/\n")
    for folder in ("node_modules/dep", "generated/app", "services/api"):
        (tmp_path / folder).mkdir(parents=True)
        (tmp_path / folder / "package.json").write_text("{}")
    assert inspect_project(tmp_path).subprojects == ["services/api"]


def test_partially_supported_ecosystems(tmp_path: Path, machine: Machine, scan) -> None:
    (tmp_path / "go.mod").write_text("module x\n\ngo 1.23\n")
    (tmp_path / "Dockerfile").write_text("FROM scratch\n")
    machine.add("go", "go version go1.20.1 linux/amd64")
    s = scan(tmp_path)
    assert s.project and s.project.partial_types == ["Go", "Docker"]
    assert find(s, "project.runtime:go").status == Status.FAILED
    assert find(s, "project.runtime:docker").status == Status.WARNING


def test_env_contents_are_never_read(
    tmp_path: Path, repository: Path, machine: Machine, scan
) -> None:
    machine.add_git()
    (repository / ".env").write_text("API_KEY=super-secret-value")
    (repository / "requirements.txt").write_text("-r .env\nflask\n")
    subprocess.run(["git", "-C", str(repository), "add", "-f", ".env"], check=True)
    s = scan(repository)
    f = find(s, "project.git.tracked_secrets")
    assert (f.status, f.severity) == (Status.FAILED, Severity.CRITICAL)
    assert "super-secret-value" not in s.model_dump_json()
    with pytest.raises(UnsafeFile):
        ProjectFiles(repository).read(".env")


@pytest.mark.parametrize(
    ("name", "secret"),
    [
        (".env", True),
        (".env.local", True),
        (".ENV", True),
        (".envrc", True),
        (".env.example", False),
        ("env.py", False),
    ],
)
def test_env_file_names(name: str, secret: bool) -> None:
    assert is_env_file(name) is secret


@pytest.mark.skipif(sys.platform == "win32", reason="needs symbolic links")
def test_links_cannot_leave_the_project(tmp_path: Path) -> None:
    outside = tmp_path / "private.json"
    outside.write_text('{"name": "outside"}')
    app = tmp_path / "app"
    app.mkdir()
    (app / "package.json").symlink_to(outside)
    (app / "link.txt").symlink_to(app / ".env")
    (app / ".env").write_text("SECRET=1")
    assert inspect_project(app).name == "app"
    with pytest.raises(UnsafeFile):
        ProjectFiles(app).read("link.txt")


def test_missing_env_file_is_only_a_possibility(tmp_path: Path, scan) -> None:
    (tmp_path / "package.json").write_text("{}")
    (tmp_path / ".env.example").write_text("KEY=")
    f = find(scan(tmp_path), "project.env_file")
    assert (f.status, f.confidence) == (Status.WARNING, "possible")


def test_ignore_rules(repository: Path, machine: Machine, scan) -> None:
    machine.add_git()
    (repository / "requirements.txt").write_text("flask\n")
    f = find(scan(repository), "project.git.ignore")
    assert f.status == Status.WARNING and f.repair
    assert f.repair.params["entries"] == [".venv/", "__pycache__/"]
    (repository / ".gitignore").write_text(".venv\n__pycache__\n")
    assert find(scan(repository), "project.git.ignore").status == Status.PASSED


def test_git_never_runs_programs_named_by_the_repository(
    repository: Path, machine: Machine, scan, tmp_path: Path
) -> None:
    marker = tmp_path / "ran"
    hook = tmp_path / "hook.sh"
    hook.write_text(f"#!/bin/sh\ntouch {marker}\n")
    hook.chmod(0o755)
    subprocess.run(
        ["git", "-C", str(repository), "config", "core.fsmonitor", str(hook)], check=True
    )
    machine.add_git()
    (repository / "requirements.txt").write_text("flask\n")
    scan(repository)
    assert not marker.exists()


def test_unfinished_merge(repository: Path, machine: Machine, scan) -> None:
    machine.add_git()
    (repository / ".git" / "MERGE_HEAD").write_text("")
    assert "merge" in find(scan(repository), "project.git.repository").title


def test_outside_a_repository(tmp_path: Path, machine: Machine, scan) -> None:
    machine.add_git()
    (tmp_path / "package.json").write_text("{}")
    assert find(scan(tmp_path), "project.git.repository").status == Status.NOT_APPLICABLE
