"""Turns a folder into structured facts, and facts into what users see."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion

from devsetup_doctor.core.models import Dependency, ProjectInfo, RuntimeRequirement
from devsetup_doctor.project import semver
from devsetup_doctor.project.analyzers import node, other, python
from devsetup_doctor.project.facts import ProjectFacts, describe_spec
from devsetup_doctor.project.files import ENV_TEMPLATE_SUFFIXES, ProjectFiles, is_env_file

if TYPE_CHECKING:
    from devsetup_doctor.core.context import ScanContext

_SUBPROJECT_MARKERS = (
    "pyproject.toml",
    "requirements.txt",
    "package.json",
    "go.mod",
    "Cargo.toml",
    "pom.xml",
)


class InvalidProject(ValueError):
    """The chosen location can't be scanned as a project."""


def resolve_project(raw: str | Path) -> Path:
    """Validate a user-chosen folder and return its real path."""
    text = str(raw).strip()
    if not text or "\0" in text:
        raise InvalidProject("Enter the path to a project folder.")
    path = Path(text).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    real = Path(os.path.realpath(path))
    if not real.exists():
        raise InvalidProject("That folder doesn't exist. Check the path and try again.")
    if not real.is_dir():
        raise InvalidProject("That's a file. Choose the folder that contains your project.")
    if real == Path(real.anchor) or real == Path(os.path.realpath(Path.home())):
        raise InvalidProject("Choose a single project folder, not your whole home folder or drive.")
    if not os.access(real, os.R_OK | os.X_OK):
        raise InvalidProject("DevSetup Doctor doesn't have permission to read that folder.")
    return real


def inspect_project(root: Path) -> ProjectFacts:
    files = ProjectFiles(root)
    facts = ProjectFacts(root=files.root, name=files.root.name, files=files)
    python.analyze(facts)
    node.analyze(facts)
    other.analyze(facts)

    try:
        names = sorted(e.name for e in os.scandir(files.root) if e.is_file())
    except OSError:
        names = []
    facts.env_files = [n for n in names if is_env_file(n)]
    facts.env_templates = [
        n for n in names if n.startswith(".env") and n.lower().endswith(ENV_TEMPLATE_SUFFIXES)
    ]
    facts.subprojects = [
        directory.relative_to(files.root).as_posix()
        for directory in files.nested_dirs()
        if any((directory / marker).is_file() for marker in _SUBPROJECT_MARKERS)
    ][:20]
    return facts


def python_satisfies(version: str, spec: str) -> bool | None:
    try:
        return SpecifierSet(spec).contains(version, prereleases=True)
    except (InvalidSpecifier, InvalidVersion):
        return None


def _with_installed(facts: ProjectFacts) -> list[Dependency]:
    result: list[Dependency] = []
    if facts.python:
        venv = facts.python.venv
        for dependency in facts.python.dependencies:
            package = venv.packages.get(canonicalize_name(dependency.name)) if venv else None
            result.append(
                dependency.model_copy(update={"installed": package.version if package else None})
            )
    if facts.node:
        for dependency in facts.node.dependencies:
            installed = facts.node.installed.get(dependency.name, {}).get("version")
            result.append(dependency.model_copy(update={"installed": installed or None}))
    return result


def project_info(context: ScanContext) -> ProjectInfo:
    facts = context.facts
    runtimes: list[RuntimeRequirement] = []
    managers: list[str] = []
    if facts.python:
        venv = facts.python.venv
        default = context.default_python
        actual = venv.version if venv and venv.usable else default.version if default else None
        managers.append(facts.python.manager)
        for item in facts.python.constraints or []:
            runtimes.append(
                RuntimeRequirement(
                    runtime="Python",
                    requirement=describe_spec(item.spec),
                    source=item.source,
                    actual=actual,
                    satisfied=python_satisfies(actual, item.spec) if actual else None,
                )
            )
        if not facts.python.constraints:
            runtimes.append(
                RuntimeRequirement(runtime="Python", requirement="", source="", actual=actual)
            )
    if facts.node:
        actual = context.node_version
        managers.append(facts.node.manager)
        for item in facts.node.constraints:
            runtimes.append(
                RuntimeRequirement(
                    runtime="Node.js",
                    requirement=describe_spec(item.spec),
                    source=item.source,
                    actual=actual,
                    satisfied=semver.satisfies(actual, item.spec) if actual else None,
                )
            )
        if not facts.node.constraints:
            runtimes.append(
                RuntimeRequirement(runtime="Node.js", requirement="", source="", actual=actual)
            )
    for tool_id, item in facts.constraints.items():
        tool = context.tools[tool_id]
        runtimes.append(
            RuntimeRequirement(
                runtime=tool.name,
                requirement=describe_spec(item.spec),
                source=item.source,
                actual=tool.version,
                satisfied=python_satisfies(tool.version, item.spec) if tool.version else None,
            )
        )
    return ProjectInfo(
        name=facts.name,
        path=str(facts.root),
        types=facts.types,
        partial_types=facts.partial_types,
        frameworks=facts.frameworks,
        package_managers=managers,
        runtimes=runtimes,
        config_files=facts.config_files,
        dependencies=_with_installed(facts),
        subprojects=facts.subprojects,
    )
