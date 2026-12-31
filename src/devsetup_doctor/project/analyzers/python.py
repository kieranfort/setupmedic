"""Reads Python project files without importing or running any of them."""

from __future__ import annotations

import ast
import configparser
import email.parser
import os
import re
import tomllib
from pathlib import Path
from typing import Any

from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name

from devsetup_doctor.core.models import Dependency
from devsetup_doctor.project.facts import (
    Constraint,
    InstalledPackage,
    ProjectFacts,
    PythonProject,
    VirtualEnvironment,
)
from devsetup_doctor.project.files import UnsafeFile

MARKERS = (
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "Pipfile",
    "poetry.lock",
    "uv.lock",
    "pdm.lock",
    "setup.py",
    "setup.cfg",
    ".python-version",
    "environment.yml",
)
VENV_NAMES = (".venv", "venv", "env", ".env")
FRAMEWORKS = {
    "django": "Django",
    "flask": "Flask",
    "fastapi": "FastAPI",
    "starlette": "Starlette",
    "streamlit": "Streamlit",
    "pytest": "pytest",
}
_LOCK_MANAGERS = {
    "uv.lock": "uv",
    "poetry.lock": "Poetry",
    "pdm.lock": "PDM",
    "Pipfile.lock": "Pipenv",
}
_URL_CREDENTIALS = re.compile(r"(\w+://)[^/\s@]+@")


def redact_url(text: str) -> str:
    return _URL_CREDENTIALS.sub(r"\1", text)


def _caret(version: str) -> str:
    """Poetry's ^1.2.3 as a PEP 440 range."""
    parts = [int(p) for p in re.findall(r"\d+", version)[:3]]
    if not parts:
        raise InvalidSpecifier(version)
    index = next((i for i, p in enumerate(parts) if p), len(parts) - 1)
    upper = [*parts[:index], parts[index] + 1]
    return f">={version},<{'.'.join(map(str, upper))}"


def _tilde(version: str) -> str:
    parts = [int(p) for p in re.findall(r"\d+", version)[:3]]
    if not parts:
        raise InvalidSpecifier(version)
    upper = [parts[0] + 1] if len(parts) == 1 else [parts[0], parts[1] + 1]
    return f">={version},<{'.'.join(map(str, upper))}"


def poetry_spec(value: str) -> str:
    """Convert a Poetry constraint to PEP 440; empty means any version."""
    out: list[str] = []
    for raw in value.split(","):
        part = raw.strip()
        if part in ("", "*"):
            continue
        if part.startswith("^"):
            out.append(_caret(part[1:].strip()))
        elif part.startswith("~") and not part.startswith("~="):
            out.append(_tilde(part[1:].strip()))
        elif part[0].isdigit():
            out.append(f"=={part}")
        else:
            out.append(part.replace(" ", ""))
    return str(SpecifierSet(",".join(out)))


def _dependency(text: str, group: str, source: str) -> Dependency | None:
    try:
        req = Requirement(text)
    except InvalidRequirement:
        return None
    if req.marker and not req.marker.evaluate({"extra": ""}):
        return None
    return Dependency(
        name=req.name,
        spec=redact_url(req.url) if req.url else str(req.specifier),
        group=group,
        source=source,
    )


def parse_requirements(
    facts: ProjectFacts, name: str, group: str, seen: set[str] | None = None
) -> tuple[list[Dependency], list[str]]:
    """Returns (dependencies, unreadable line numbers), following -r includes."""
    seen = seen if seen is not None else set()
    if name in seen or len(seen) > 20:
        return [], []
    seen.add(name)
    dependencies: list[Dependency] = []
    invalid: list[str] = []
    text = facts.files.read(name)
    logical, start = "", 0
    for number, raw in enumerate(text.splitlines(), start=1):
        start = start or number
        if raw.rstrip().endswith("\\"):
            logical += raw.rstrip()[:-1] + " "
            continue
        line = re.sub(r"(^|\s)#.*$", "", logical + raw).strip()
        current, logical, start = start, "", 0
        if not line:
            continue
        include = re.match(r"^(?:-r|--requirement)[\s=]+(\S+)$", line)
        if include:
            nested = os.path.normpath(os.path.join(os.path.dirname(name), include[1]))
            try:
                deps, bad = parse_requirements(facts, nested, group, seen)
                dependencies += deps
                invalid += bad
            except (OSError, UnsafeFile, UnicodeDecodeError):
                invalid.append(f"{name} line {current}: includes {nested}, which can't be read")
            continue
        if line.startswith("-") or re.match(r"^(\.|/|[a-z+]+://)", line):
            continue  # Options, local paths and bare URLs carry no package name.
        requirement = re.split(r"\s--(?:hash|config-settings|global-option)", line)[0].strip()
        try:
            Requirement(requirement)
        except InvalidRequirement:
            invalid.append(f"{name} line {current}: not a valid requirement")
            continue
        dependency = _dependency(requirement, group, name)
        if dependency:
            dependencies.append(dependency)
    return dependencies, invalid


def _table(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _read_pyproject(facts: ProjectFacts, py: PythonProject) -> dict[str, Any]:
    source = "pyproject.toml"
    data = tomllib.loads(facts.files.read(source))
    project = _table(data.get("project"))
    if isinstance(project.get("name"), str):
        facts.name = project["name"]
    if isinstance(project.get("requires-python"), str):
        SpecifierSet(project["requires-python"])
        py.constraints.append(Constraint(project["requires-python"], source))

    groups: dict[str, Any] = {"main": project.get("dependencies", [])}
    groups.update(
        {f"extra: {k}": v for k, v in _table(project.get("optional-dependencies")).items()}
    )
    groups.update({f"group: {k}": v for k, v in _table(data.get("dependency-groups")).items()})
    for group, items in groups.items():
        if not isinstance(items, list):
            raise ValueError(f"'{group}' dependencies must be a list")
        for item in items:
            if isinstance(item, dict):
                continue  # {include-group = "..."}
            Requirement(str(item))
            dependency = _dependency(str(item), group, source)
            if dependency:
                py.dependencies.append(dependency)

    tool = _table(data.get("tool"))
    poetry = _table(tool.get("poetry"))
    if poetry:
        if isinstance(poetry.get("name"), str):
            facts.name = poetry["name"]
        poetry_groups: dict[str, Any] = {
            "main": poetry.get("dependencies"),
            "group: dev": poetry.get("dev-dependencies"),
        }
        for name, table in _table(poetry.get("group")).items():
            poetry_groups[f"group: {name}"] = _table(table).get("dependencies")
        for group, items in poetry_groups.items():
            for name, value in _table(items).items():
                detail = _table(value)
                spec = value if isinstance(value, str) else str(detail.get("version", ""))
                if name.lower() == "python":
                    py.constraints.append(Constraint(poetry_spec(spec), source))
                    continue
                optional = detail.get("optional") is True or detail.get("markers")
                py.dependencies.append(
                    Dependency(
                        name=name,
                        spec=poetry_spec(spec),
                        group="extra: optional" if optional else group,
                        source=source,
                    )
                )
    py.is_package = bool(data.get("build-system"))
    return tool


def _read_pipfile(facts: ProjectFacts, py: PythonProject) -> None:
    data = tomllib.loads(facts.files.read("Pipfile"))
    requires = _table(data.get("requires"))
    version = requires.get("python_full_version") or requires.get("python_version")
    if isinstance(version, str):
        spec = f"=={version}" if version.count(".") > 1 else f"=={version}.*"
        py.constraints.append(Constraint(str(SpecifierSet(spec)), "Pipfile"))
    for section, group in (("packages", "main"), ("dev-packages", "group: dev")):
        for name, value in _table(data.get(section)).items():
            spec = value if isinstance(value, str) else str(_table(value).get("version", ""))
            py.dependencies.append(
                Dependency(
                    name=name, spec="" if spec == "*" else spec, group=group, source="Pipfile"
                )
            )


def _read_setup_cfg(facts: ProjectFacts, py: PythonProject) -> None:
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(facts.files.read("setup.cfg"))
    if parser.has_option("options", "python_requires"):
        spec = parser.get("options", "python_requires").strip()
        SpecifierSet(spec)
        py.constraints.append(Constraint(spec, "setup.cfg"))
    if parser.has_option("options", "install_requires"):
        for line in parser.get("options", "install_requires").splitlines():
            dependency = _dependency(line.strip(), "main", "setup.cfg") if line.strip() else None
            if dependency:
                py.dependencies.append(dependency)


def _read_setup_py(facts: ProjectFacts, py: PythonProject) -> None:
    """Pull literal arguments out of setup() from its syntax tree."""
    tree = ast.parse(facts.files.read("setup.py"))
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and node.keywords):
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else None
        name = node.func.id if isinstance(node.func, ast.Name) else name
        if name != "setup":
            continue
        for keyword in node.keywords:
            try:
                value = ast.literal_eval(keyword.value)
            except ValueError:
                continue  # Computed at run time, so it can't be known safely.
            if keyword.arg == "python_requires" and isinstance(value, str):
                SpecifierSet(value)
                py.constraints.append(Constraint(value, "setup.py"))
            elif keyword.arg == "install_requires" and isinstance(value, list):
                for item in value:
                    dependency = _dependency(str(item), "main", "setup.py")
                    if dependency:
                        py.dependencies.append(dependency)


def _read_python_version(facts: ProjectFacts, py: PythonProject) -> None:
    lines = facts.files.read(".python-version").splitlines()
    version = next((ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")), "")
    match = re.match(r"^(?:cpython[-@])?(\d+(?:\.\d+){0,2})$", version)
    if not match:
        raise ValueError("Expected a version such as 3.12")
    number = match[1]
    spec = f"=={number}" if number.count(".") == 2 else f"=={number}.*"
    py.constraints.append(Constraint(spec, ".python-version"))


def _describe(exc: Exception) -> str:
    """A useful message that never quotes file contents."""
    if isinstance(exc, tomllib.TOMLDecodeError):
        where = re.search(r"\(at .*\)", str(exc))
        return f"Invalid TOML {where.group(0)}" if where else "Invalid TOML"
    if isinstance(exc, SyntaxError):
        return f"Python syntax error on line {exc.lineno}"
    if isinstance(exc, InvalidSpecifier):
        return "Contains an invalid version requirement"
    if isinstance(exc, InvalidRequirement):
        return "Contains an invalid dependency declaration"
    if isinstance(exc, configparser.Error):
        line = getattr(exc, "lineno", None)
        return f"Invalid configuration syntax{f' on line {line}' if line else ''}"
    if isinstance(exc, UnicodeDecodeError):
        return "The file is not valid UTF-8 text"
    if isinstance(exc, UnsafeFile | ValueError):
        return str(exc)
    return "The file could not be read"


def _read_lock(facts: ProjectFacts, py: PythonProject, name: str) -> None:
    data = tomllib.loads(facts.files.read(name))
    packages = data.get("package")
    if isinstance(packages, list):
        py.locked[name] = {
            canonicalize_name(p["name"])
            for p in packages
            if isinstance(p, dict) and isinstance(p.get("name"), str)
        }


def read_installed(site_packages: Path) -> dict[str, InstalledPackage]:
    """Installed packages from their metadata files; no package is imported."""
    packages: dict[str, InstalledPackage] = {}
    try:
        entries = [e for e in os.scandir(site_packages) if e.name.endswith(".dist-info")]
    except OSError:
        return packages
    for entry in entries:
        try:
            with open(Path(entry.path) / "METADATA", encoding="utf-8", errors="replace") as handle:
                headers = email.parser.Parser().parse(handle, headersonly=True)
        except OSError:
            continue
        name, version = headers.get("Name"), headers.get("Version")
        if name and version:
            packages[canonicalize_name(name)] = InstalledPackage(
                name, version, list(headers.get_all("Requires-Dist") or [])
            )
    return packages


def inspect_venv(path: Path) -> VirtualEnvironment | None:
    config = path / "pyvenv.cfg"
    if not config.is_file():
        return None
    venv = VirtualEnvironment(path=path, name=path.name)
    try:
        lines = config.read_text(encoding="utf-8", errors="replace").splitlines()
        pairs = (line.partition("=") for line in lines if "=" in line)
        values = {key.strip().lower(): value.strip() for key, _, value in pairs}
    except OSError:
        venv.problem = "Its configuration file can't be read."
        return venv
    version = values.get("version_info") or values.get("version") or ""
    match = re.match(r"\d+\.\d+(?:\.\d+)?", version)
    venv.version = match.group(0) if match else None

    pythons = [path / "bin" / "python", path / "Scripts" / "python.exe"]
    if not any(p.exists() for p in pythons):
        linked = any(p.is_symlink() for p in pythons)
        venv.problem = (
            "It points to a Python installation that no longer exists."
            if linked
            else "Its Python executable is missing."
        )
    sites = [*path.glob("lib/python3.*/site-packages"), path / "Lib" / "site-packages"]
    for site in sites:
        if site.is_dir():
            venv.packages = read_installed(site)
            break
    return venv


def analyze(facts: ProjectFacts) -> None:
    present = [name for name in (*MARKERS, "Pipfile.lock") if facts.files.exists(name)]
    extra = sorted(
        p.name
        for p in facts.root.glob("requirements*.txt")
        if p.name not in present and p.is_file()
    )[:10]
    present += extra
    if not present:
        return
    py = facts.python = PythonProject()
    facts.types.append("Python")
    tool: dict[str, Any] = {}

    for name in present:
        try:
            if name == "pyproject.toml":
                tool = _read_pyproject(facts, py)
            elif name.startswith("requirements"):
                group = "main" if name == "requirements.txt" else "group: dev"
                dependencies, invalid = parse_requirements(facts, name, group)
                py.dependencies += dependencies
                if invalid:
                    raise ValueError("; ".join(invalid[:5]))
            elif name == "Pipfile":
                _read_pipfile(facts, py)
            elif name == "setup.cfg":
                _read_setup_cfg(facts, py)
            elif name == "setup.py":
                _read_setup_py(facts, py)
                py.is_package = True
            elif name == ".python-version":
                _read_python_version(facts, py)
            elif name in _LOCK_MANAGERS:
                py.lockfiles.append(name)
                if name != "Pipfile.lock":
                    _read_lock(facts, py, name)
            facts.record(name, "Python")
        except (ValueError, SyntaxError, OSError, UnsafeFile, configparser.Error) as exc:
            facts.record(name, "Python", _describe(exc))

    if py.lockfiles:
        py.manager, py.manager_evidence = _LOCK_MANAGERS[py.lockfiles[0]], py.lockfiles[0]
    else:
        for key, manager in (
            ("poetry", "Poetry"),
            ("uv", "uv"),
            ("pdm", "PDM"),
            ("hatch", "Hatch"),
        ):
            table = _table(tool.get(key))
            # [tool.hatch.build] only selects the build backend, not the workflow.
            if table and (key != "hatch" or "envs" in table):
                py.manager, py.manager_evidence = manager, f"[tool.{key}] in pyproject.toml"
                break
        else:
            if "Pipfile" in present:
                py.manager, py.manager_evidence = "Pipenv", "Pipfile"
            elif "environment.yml" in present:
                py.manager, py.manager_evidence = "Conda", "environment.yml"
            else:
                py.manager_evidence = "No other package manager is configured"

    for directory in VENV_NAMES:
        venv = inspect_venv(facts.root / directory)
        if venv:
            py.venvs.append(venv)

    names = {canonicalize_name(d.name) for d in py.dependencies}
    facts.frameworks += [label for key, label in FRAMEWORKS.items() if key in names]
    if facts.files.exists("manage.py") and "Django" not in facts.frameworks:
        facts.frameworks.append("Django")
