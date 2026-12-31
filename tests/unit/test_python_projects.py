from __future__ import annotations

import sys
from pathlib import Path

import pytest
from tests.support import Machine, copy_fixture, evidence, find, make_venv

from devsetup_doctor.core.models import Status
from devsetup_doctor.project.analyzers.python import poetry_spec
from devsetup_doctor.project.detector import InvalidProject, inspect_project, resolve_project


@pytest.fixture
def app(tmp_path: Path) -> Path:
    return copy_fixture("python-app", tmp_path / "app")


GOOD = {
    "fastapi": ("0.115.0", ["pydantic>=2"]),
    "pydantic": ("2.10.0", []),
    "httpx": ("0.28.0", []),
    "pytest": ("8.3.0", ["colorama; sys_platform == 'nonexistent'"]),
}


def test_detects_the_fixture(app: Path, machine: Machine, scan) -> None:
    machine.add_python("3.12.4")
    s = scan(app)
    assert s.project and s.project.name == "sample-api"
    assert s.project.types == ["Python"]
    assert {"FastAPI", "pytest"} <= set(s.project.frameworks)
    assert s.project.runtimes[0].satisfied is True


def test_missing_environment(app: Path, machine: Machine, scan) -> None:
    machine.add_python("3.12.4")
    s = scan(app)
    f = find(s, "project.python.venv")
    assert f.status == Status.FAILED and f.repair and f.repair.kind == "create_venv"
    # Without an environment there's no evidence about packages either way.
    assert find(s, "project.python.dependencies").status == Status.SKIPPED


def test_healthy_project(app: Path, machine: Machine, scan) -> None:
    machine.add_python("3.12.4")
    make_venv(app, packages=GOOD)
    s = scan(app)
    assert s.problems == []
    assert find(s, "project.python.dependencies").status == Status.PASSED
    assert find(s, "project.python.consistency").status == Status.PASSED


def test_missing_and_mismatched_packages(app: Path, machine: Machine, scan) -> None:
    machine.add_python("3.12.4")
    make_venv(app, packages={"fastapi": ("0.90.0", []), "pytest": ("8.3.0", [])})
    s = scan(app)
    assert "httpx" in evidence(find(s, "project.python.dependencies:missing"))
    assert "has 0.90.0" in evidence(find(s, "project.python.dependencies:version"))["fastapi"]


def test_missing_development_package_is_only_a_warning(app: Path, machine: Machine, scan) -> None:
    machine.add_python("3.12.4")
    make_venv(app, packages={k: v for k, v in GOOD.items() if k != "pytest"})
    s = scan(app)
    assert find(s, "project.python.dependencies:missing-dev").status == Status.WARNING
    assert s.counts.failed == 0


def test_broken_installed_requirement(app: Path, machine: Machine, scan) -> None:
    machine.add_python("3.12.4")
    make_venv(app, packages={**GOOD, "pydantic": ("1.10.0", [])})
    f = find(scan(app), "project.python.consistency")
    assert f.status == Status.WARNING and "has 1.10.0" in f.evidence[0].value


def test_environment_with_wrong_python(app: Path, machine: Machine, scan) -> None:
    machine.add_python("3.12.4")
    make_venv(app, version="3.9.1", packages=GOOD)
    f = find(scan(app), "project.python.version")
    assert f.status == Status.FAILED and f.repair and f.repair.kind == "recreate_venv"


def test_environment_without_python(app: Path, machine: Machine, scan) -> None:
    machine.add_python("3.12.4")
    make_venv(app, python=False)
    assert find(scan(app), "project.python.venv").status == Status.FAILED


@pytest.mark.skipif(sys.platform == "win32", reason="needs symbolic links")
def test_environment_whose_python_was_removed(app: Path, machine: Machine, scan) -> None:
    venv = make_venv(app, python=False)
    (venv / "bin").mkdir()
    (venv / "bin" / "python").symlink_to("/no/such/python3.12")
    assert "no longer exists" in find(scan(app), "project.python.venv").description


def test_only_another_python_is_compatible(app: Path, machine: Machine, scan) -> None:
    machine.add_python("3.9.6")
    machine.add_python("3.13.1", "python3.13")
    f = find(scan(app), "project.python.version")
    assert f.status == Status.WARNING and f.repair and f.repair.kind == "switch_python"


def test_no_compatible_python(app: Path, machine: Machine, scan) -> None:
    machine.add_python("3.9.6")
    f = find(scan(app), "project.python.version")
    assert f.status == Status.FAILED and f.repair and f.repair.kind == "install_python"


def test_conflicting_version_files(app: Path, machine: Machine, scan) -> None:
    machine.add_python("3.12.4")
    (app / ".python-version").write_text("3.9\n")
    f = find(scan(app), "project.python.version_conflict")
    assert f.status == Status.FAILED and f.repair and f.repair.params["version"] == "3.12"


def test_contradictory_requirements(app: Path, scan) -> None:
    (app / "requirements.txt").write_text("httpx==0.20.0\n")
    f = find(scan(app), "project.python.declarations")
    assert f.status == Status.FAILED and "0.20.0" in evidence(f)["httpx"]


def test_overlapping_requirements_agree(app: Path, scan) -> None:
    (app / "requirements.txt").write_text("httpx==0.28.0\n")
    assert find(scan(app), "project.python.declarations").status == Status.PASSED


def test_stale_and_competing_lockfiles(app: Path, scan) -> None:
    (app / "uv.lock").write_text(
        'version = 1\n[[package]]\nname = "fastapi"\nversion = "0.115.0"\n'
    )
    (app / "poetry.lock").write_text("")
    s = scan(app)
    assert find(s, "project.python.lockfile:multiple").status == Status.WARNING
    assert "httpx" in find(s, "project.python.lockfile:uv.lock").description


def test_different_active_environment(app: Path, machine: Machine, scan) -> None:
    make_venv(app, packages=GOOD)
    machine.env.virtual_env = str(machine.root / "other")
    assert find(scan(app), "project.python.active_environment").status == Status.WARNING


def test_poetry_environment_is_not_reported_missing(tmp_path: Path, scan) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.poetry]\nname = "p"\n[tool.poetry.dependencies]\npython = "^3.11"\ndjango = "^5.0"\n'
    )
    s = scan(tmp_path)
    assert find(s, "project.python.venv").status == Status.SKIPPED
    assert s.project and s.project.package_managers == ["Poetry"]
    assert "Django" in s.project.frameworks


@pytest.mark.parametrize(
    ("value", "inside", "outside"),
    [
        ("^3.11", "3.13.0", "4.0.0"),
        ("^0.2.3", "0.2.9", "0.3.0"),
        ("~1.2", "1.2.9", "1.3.0"),
        ("1.2.3", "1.2.3", "1.2.4"),
        (">=1,<2", "1.5", "2.0"),
    ],
)
def test_poetry_constraints(value: str, inside: str, outside: str) -> None:
    from packaging.specifiers import SpecifierSet

    spec = SpecifierSet(poetry_spec(value))
    assert inside in spec and outside not in spec


def test_requirements_syntax(tmp_path: Path) -> None:
    (tmp_path / "base.txt").write_text("django>=5\n-r requirements.txt\n")
    (tmp_path / "requirements.txt").write_text(
        "# comment\n-r base.txt\n--index-url https://user:hunter2@example.com/simple\n"
        "requests[socks]==2.32.0 \\\n    --hash=sha256:abc\n"
        "mine @ https://user:hunter2@example.com/mine.whl\n-e .\n"
        "pywin32; sys_platform == 'nonexistent'\n"
    )
    facts = inspect_project(tmp_path)
    assert facts.python
    deps = {d.name: d.spec for d in facts.python.dependencies}
    assert deps == {
        "django": ">=5",
        "requests": "==2.32.0",
        "mine": "https://example.com/mine.whl",
    }


def test_setup_py_is_read_but_never_run(tmp_path: Path) -> None:
    marker = tmp_path / "ran"
    (tmp_path / "setup.py").write_text(
        f"open({str(marker)!r}, 'w').close()\nfrom setuptools import setup\n"
        "setup(name='x', python_requires='>=3.9', install_requires=['flask>=2'])\n"
    )
    facts = inspect_project(tmp_path)
    assert not marker.exists()
    assert facts.python and facts.python.constraints[0].spec == ">=3.9"
    assert "Flask" in facts.frameworks


def test_pipfile_and_setup_cfg(tmp_path: Path) -> None:
    (tmp_path / "Pipfile").write_text(
        '[packages]\nflask = "*"\n[dev-packages]\npytest = ">=8"\n[requires]\npython_version = "3.12"\n'
    )
    (tmp_path / "setup.cfg").write_text(
        "[options]\npython_requires = >=3.10\ninstall_requires =\n  click\n"
    )
    facts = inspect_project(tmp_path)
    assert facts.python and facts.python.manager == "Pipenv"
    assert {c.source for c in facts.python.constraints} == {"Pipfile", "setup.cfg"}
    assert {d.name for d in facts.python.dependencies} == {"flask", "pytest", "click"}


def test_nothing_in_the_project_is_executed(app: Path, machine: Machine, scan) -> None:
    machine.add_python("3.12.4")
    machine.add_git()
    make_venv(app, packages=GOOD)
    scan(app)
    assert not [c for c in machine.runner.calls if c[0].startswith(str(app))]


@pytest.mark.parametrize("bad", ["", "/no/such/folder", "\0", str(Path.home()), Path.home().anchor])
def test_unsuitable_folders_are_refused(bad: str) -> None:
    with pytest.raises(InvalidProject):
        resolve_project(bad)


def test_a_file_is_not_a_project(app: Path) -> None:
    with pytest.raises(InvalidProject):
        resolve_project(app / "main.py")
