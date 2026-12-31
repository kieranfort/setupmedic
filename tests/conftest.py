from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from devsetup_doctor.core.engine import DiagnosticEngine
from devsetup_doctor.core.models import Scan
from devsetup_doctor.core.settings import Settings
from tests.support import Machine


@pytest.fixture(autouse=True)
def isolated_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "data"
    monkeypatch.setenv("DEVDOCTOR_DATA_DIR", str(directory))
    return directory


@pytest.fixture(autouse=True)
def normal_user(monkeypatch: pytest.MonkeyPatch) -> None:
    """CI's Windows machines run as administrator, where repairs are refused."""
    for module in ("service", "api.routes.app_state"):
        monkeypatch.setattr(f"devsetup_doctor.{module}.is_elevated", lambda: False)


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return Machine(tmp_path / "machine")


@pytest.fixture
def scan(machine: Machine) -> Callable[..., Scan]:
    def run(project: Path | None = None, **settings: object) -> Scan:
        engine = DiagnosticEngine(Settings(**settings), machine.env, machine.runner)
        return engine.scan(project)

    return run


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path
