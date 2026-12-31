"""What was learned by reading a project's files. Nothing here is executed."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from devsetup_doctor.core.models import ConfigFile, Dependency
from devsetup_doctor.project.files import ProjectFiles


def describe_spec(spec: str) -> str:
    """A pin such as `==3.12.*` the way the project wrote it: `3.12`."""
    return re.sub(r"(?<![<>!~=])===?\s*(\d+(?:\.\d+)*)(?:\.\*)?(?=,|$)", r"\1", spec).replace(
        ",", ", "
    )


@dataclass(frozen=True)
class Constraint:
    """A version requirement and the file that states it."""

    spec: str
    source: str


@dataclass
class InstalledPackage:
    name: str
    version: str
    requires: list[str] = field(default_factory=list)


@dataclass
class VirtualEnvironment:
    path: Path
    name: str
    version: str | None = None
    problem: str | None = None
    packages: dict[str, InstalledPackage] = field(default_factory=dict)

    @property
    def usable(self) -> bool:
        return self.problem is None


@dataclass
class PythonProject:
    dependencies: list[Dependency] = field(default_factory=list)
    constraints: list[Constraint] = field(default_factory=list)
    manager: str = "pip"
    manager_evidence: str = ""
    lockfiles: list[str] = field(default_factory=list)
    locked: dict[str, set[str]] = field(default_factory=dict)  # lockfile -> package names
    venvs: list[VirtualEnvironment] = field(default_factory=list)
    is_package: bool = False

    @property
    def venv(self) -> VirtualEnvironment | None:
        return next((v for v in self.venvs if v.usable), self.venvs[0] if self.venvs else None)


@dataclass
class NodeProject:
    manifest: dict[str, Any] = field(default_factory=dict)
    dependencies: list[Dependency] = field(default_factory=list)
    constraints: list[Constraint] = field(default_factory=list)
    manager: str = "npm"
    manager_evidence: str = ""
    declared_manager: str | None = None
    lockfiles: list[str] = field(default_factory=list)
    lock_root: dict[str, str] | None = None  # What package-lock.json was built from.
    has_node_modules: bool = False
    uses_pnp: bool = False
    in_workspace: bool = False
    installed: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass
class ProjectFacts:
    root: Path
    name: str
    files: ProjectFiles
    config_files: list[ConfigFile] = field(default_factory=list)
    types: list[str] = field(default_factory=list)
    partial_types: list[str] = field(default_factory=list)
    frameworks: list[str] = field(default_factory=list)
    constraints: dict[str, Constraint] = field(default_factory=dict)  # Other runtimes.
    subprojects: list[str] = field(default_factory=list)
    env_files: list[str] = field(default_factory=list)
    env_templates: list[str] = field(default_factory=list)
    python: PythonProject | None = None
    node: NodeProject | None = None

    def record(self, name: str, ecosystem: str, error: str | None = None) -> None:
        self.config_files.append(
            ConfigFile(name=name, ecosystem=ecosystem, valid=error is None, error=error)
        )
