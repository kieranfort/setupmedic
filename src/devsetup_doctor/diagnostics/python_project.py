from __future__ import annotations

import os
from collections.abc import Iterable
from itertools import pairwise

from packaging.markers import UndefinedEnvironmentName
from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version

from devsetup_doctor.core.context import ScanContext
from devsetup_doctor.core.models import (
    Category,
    Confidence,
    Dependency,
    Finding,
    RepairHint,
    ScanKind,
    Severity,
    Status,
    Topic,
)
from devsetup_doctor.core.registry import Check, check
from devsetup_doctor.diagnostics.common import listing, plural
from devsetup_doctor.project.detector import python_satisfies
from devsetup_doctor.project.facts import Constraint, PythonProject, describe_spec

# These keep environments in their own folder by default, not in the project.
_EXTERNAL_ENVIRONMENTS = {"Poetry", "Pipenv", "Conda", "Hatch"}


def combined_spec(constraints: Iterable[Constraint]) -> str:
    return ",".join(c.spec for c in constraints)


def _runtime_dependencies(py: PythonProject) -> list[Dependency]:
    """Required packages; extras are optional by definition."""
    seen: set[tuple[str, str]] = set()
    result = []
    for dep in py.dependencies:
        key = (canonicalize_name(dep.name), dep.group)
        if not dep.group.startswith("extra:") and key not in seen:
            seen.add(key)
            result.append(dep)
    return result


@check(
    "project.python.version",
    "Python version meets the project's requirement",
    category=Category.PYTHON,
    topic=Topic.RUNTIME,
    scope=ScanKind.PROJECT,
)
def version_requirement(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    py = ctx.facts.python
    if py is None:
        return
    if not py.constraints:
        yield c.finding(
            Status.NOT_APPLICABLE,
            "The project doesn't state a Python version",
            "There's no requirement to compare with.",
            docs_url="https://packaging.python.org/en/latest/guides/writing-pyproject-toml/",
        )
        return
    spec = combined_spec(py.constraints)
    evidence: list[tuple[str, object]] = [
        (f"Required by {r.source}", describe_spec(r.spec)) for r in py.constraints
    ]
    venv = py.venv
    if venv and venv.usable and venv.version:
        evidence.append((f"Python in {venv.name}", venv.version))
        if python_satisfies(venv.version, spec):
            yield c.finding(
                Status.PASSED,
                f"Python {venv.version} meets the requirement",
                "The project's virtual environment uses a compatible Python.",
                evidence=evidence,
            )
        else:
            yield c.finding(
                Status.FAILED,
                f"The virtual environment uses the wrong Python ({venv.version})",
                f"The project needs Python {describe_spec(spec)}.",
                severity=Severity.HIGH,
                evidence=evidence,
                explanation=(
                    "A virtual environment keeps the Python it was created with. Syntax errors and "
                    "“requires a different Python” messages are typical results."
                ),
                recommendation="Create a new virtual environment with a compatible Python.",
                repair=RepairHint(
                    kind="recreate_venv", params={"requirement": spec, "venv": venv.name}
                ),
            )
        return
    compatible = [p for p in ctx.pythons if not p.is_venv and python_satisfies(p.version, spec)]
    default = ctx.default_python
    evidence.append(("Default Python", default.version if default else "Not found"))
    if default and python_satisfies(default.version, spec):
        yield c.finding(
            Status.PASSED,
            f"Python {default.version} meets the requirement",
            "The default interpreter is compatible.",
            evidence=evidence,
        )
    elif compatible:
        evidence += [
            ("Compatible version found", f"{p.version} at {p.path}") for p in compatible[:3]
        ]
        yield c.finding(
            Status.WARNING,
            f"The default Python{f' ({default.version})' if default else ''} doesn't fit this project",
            f"The project needs Python {describe_spec(spec)}. A compatible version is installed.",
            severity=Severity.HIGH,
            evidence=evidence,
            explanation=(
                "Running the project with the default `python3` would use an incompatible version."
            ),
            recommendation=f"Create the project's virtual environment with Python {compatible[0].version}.",
            repair=RepairHint(
                kind="switch_python", params={"requirement": spec, "path": compatible[0].path}
            ),
        )
    else:
        yield c.finding(
            Status.FAILED,
            "No compatible Python is installed",
            f"The project needs Python {describe_spec(spec)}.",
            severity=Severity.HIGH,
            evidence=[
                *evidence,
                ("Versions found", ", ".join(p.version for p in ctx.pythons) or "None"),
            ],
            explanation="The project can't be installed or run without a compatible interpreter.",
            recommendation="Install a compatible Python version alongside your current one.",
            docs_url="https://www.python.org/downloads/",
            repair=RepairHint(kind="install_python", params={"requirement": spec}),
        )


@check(
    "project.python.version_conflict",
    "Python version requirements agree",
    category=Category.PYTHON,
    topic=Topic.CONFIGURATION,
    scope=ScanKind.PROJECT,
)
def version_conflict(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    py = ctx.facts.python
    if py is None or len(py.constraints) < 2:
        return
    evidence = [(r.source, describe_spec(r.spec)) for r in py.constraints]
    try:
        spec = SpecifierSet(combined_spec(py.constraints))
    except InvalidSpecifier:
        return
    candidates = [f"3.{minor}.{patch}" for minor in range(0, 30) for patch in range(0, 40)]
    if any(spec.contains(v) for v in candidates):
        yield c.finding(
            Status.PASSED,
            "Python version requirements agree",
            "At least one Python version satisfies every file.",
            evidence=evidence,
        )
        return
    pinned = next((r for r in py.constraints if r.source == ".python-version"), None)
    others = combined_spec(r for r in py.constraints if r.source != ".python-version")
    installed = [p for p in ctx.pythons if not p.is_venv and python_satisfies(p.version, others)]
    yield c.finding(
        Status.FAILED,
        "The project asks for conflicting Python versions",
        "No single Python version can satisfy all of these files.",
        severity=Severity.HIGH,
        evidence=evidence,
        explanation="Different tools read different files, so they'll disagree about what to use.",
        recommendation="Decide which version is right, then make the files match.",
        repair=RepairHint(
            kind="pin_version_file" if pinned and installed else "version_conflict",
            params={
                "file": ".python-version",
                "version": ".".join(installed[0].version.split(".")[:2]) if installed else "",
                "requirement": others,
                "language": "Python",
            },
        ),
    )


@check(
    "project.python.venv",
    "Project has a virtual environment",
    category=Category.PYTHON,
    topic=Topic.ENVIRONMENT,
    scope=ScanKind.PROJECT,
)
def virtual_environment(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    py = ctx.facts.python
    if py is None:
        return
    for venv in py.venvs:
        if venv.usable:
            yield c.finding(
                Status.PASSED,
                f"The virtual environment in {venv.name} is intact",
                "It has a Python executable and valid configuration.",
                evidence=[
                    ("Folder", venv.name),
                    ("Python", venv.version or "unknown"),
                    ("Installed packages", len(venv.packages)),
                ],
            )
            return
    spec = combined_spec(py.constraints)
    if py.venvs:
        venv = py.venvs[0]
        yield c.finding(
            Status.FAILED,
            f"The virtual environment in {venv.name} is broken",
            venv.problem or "It can't be used.",
            severity=Severity.HIGH,
            evidence=[("Folder", venv.name), ("Created with Python", venv.version or "unknown")],
            explanation=(
                "Environments depend on the Python that created them and on their own location. "
                "Upgrading or removing Python, or moving the project, breaks them."
            ),
            recommendation="Set the broken folder aside and create a new environment.",
            docs_url="https://docs.python.org/3/library/venv.html",
            repair=RepairHint(
                kind="recreate_venv", params={"requirement": spec, "venv": venv.name}
            ),
        )
        return
    if py.manager in _EXTERNAL_ENVIRONMENTS:
        yield c.finding(
            Status.SKIPPED,
            f"{py.manager} manages this project's environment",
            f"{py.manager} usually keeps environments outside the project, where they aren't inspected.",
            evidence=[("Package manager", py.manager), ("Detected from", py.manager_evidence)],
            recommendation=f"Use {py.manager}'s own command to check its environment.",
        )
        return
    if not py.dependencies:
        yield c.finding(
            Status.NOT_APPLICABLE,
            "No virtual environment, and none is needed yet",
            "The project doesn't declare any packages.",
        )
        return
    yield c.finding(
        Status.FAILED,
        "The project has no virtual environment",
        "Its packages have nowhere isolated to be installed.",
        severity=Severity.HIGH,
        evidence=[
            ("Looked for", ".venv, venv, env"),
            ("Declared packages", len(_runtime_dependencies(py))),
        ],
        explanation=(
            "A virtual environment is a private folder of packages for one project. Without it, "
            "packages are either missing or shared with everything else on the machine."
        ),
        recommendation="Create a virtual environment, then install the project's packages into it.",
        docs_url="https://docs.python.org/3/library/venv.html",
        repair=RepairHint(kind="create_venv", params={"requirement": spec}),
    )


@check(
    "project.python.active_environment",
    "The right environment is active",
    category=Category.PYTHON,
    topic=Topic.ENVIRONMENT,
    scope=ScanKind.PROJECT,
)
def active_environment(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    py, active = ctx.facts.python, ctx.env.virtual_env
    if py is None or not py.venv or not py.venv.usable:
        return
    if not active:
        yield c.finding(
            Status.NOT_APPLICABLE,
            "No virtual environment is active in this terminal",
            f"Activate {py.venv.name} before running the project.",
            evidence=[("Project environment", py.venv.name)],
        )
        return
    if os.path.realpath(active) == os.path.realpath(py.venv.path):
        yield c.finding(
            Status.PASSED,
            "The project's environment is active",
            "Commands in this terminal use the project's packages.",
            evidence=[("Active environment", active)],
        )
        return
    yield c.finding(
        Status.WARNING,
        "A different project's environment is active",
        "Commands in this terminal use packages from somewhere else.",
        severity=Severity.MEDIUM,
        evidence=[("Active", active), ("This project's", str(py.venv.path))],
        explanation="Packages installed for this project won't be found while another is active.",
        recommendation="Deactivate it, then activate this project's environment.",
        repair=RepairHint(kind="environment_selection", params={"venv": py.venv.name}),
    )


@check(
    "project.python.dependencies",
    "Required Python packages are installed",
    category=Category.PYTHON,
    topic=Topic.DEPENDENCIES,
    scope=ScanKind.PROJECT,
)
def dependencies(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    py = ctx.facts.python
    if py is None:
        return
    declared = _runtime_dependencies(py)
    if not declared:
        yield c.finding(
            Status.NOT_APPLICABLE, "No Python packages are declared", "There's nothing to install."
        )
        return
    venv = py.venv
    if venv is None or not venv.usable:
        yield c.finding(
            Status.SKIPPED,
            "Installed Python packages couldn't be checked",
            "There's no working virtual environment to look in.",
            evidence=[("Declared packages", len(declared))],
            recommendation="Fix the virtual environment first, then scan again.",
        )
        return
    missing: dict[bool, list[Dependency]] = {True: [], False: []}
    wrong: list[tuple[Dependency, str]] = []
    for dep in declared:
        package = venv.packages.get(canonicalize_name(dep.name))
        if package is None:
            missing[dep.group == "main"].append(dep)
        elif dep.spec and python_satisfies(package.version, dep.spec) is False:
            wrong.append((dep, package.version))
    install = RepairHint(kind="install_python_deps", params={"venv": venv.name})
    for required, items in missing.items():
        if not items:
            continue
        label = "required" if required else "development"
        yield c.finding(
            Status.FAILED if required else Status.WARNING,
            f"{plural(len(items), f'{label} package is', f'{label} packages are')} not installed",
            f"Missing from {venv.name}: {listing(d.name for d in items)}.",
            key="missing" if required else "missing-dev",
            severity=Severity.HIGH if required else Severity.LOW,
            evidence=[(d.name, f"{d.spec or 'any version'} ({d.source})") for d in items[:20]],
            explanation="Importing a missing package stops the program with ModuleNotFoundError."
            if required
            else "The project may run, but its tests or developer tools won't.",
            recommendation="Install the project's packages into its virtual environment.",
            docs_url="https://packaging.python.org/en/latest/tutorials/installing-packages/",
            repair=install,
        )
    if wrong:
        yield c.finding(
            Status.WARNING,
            f"{plural(len(wrong), 'package has', 'packages have')} the wrong version",
            "The installed versions don't match what the project asks for.",
            key="version",
            severity=Severity.MEDIUM,
            evidence=[
                (d.name, f"needs {d.spec}, has {version} ({d.source})") for d, version in wrong[:20]
            ],
            explanation="Functions may be missing or behave differently from what the code expects.",
            recommendation="Reinstall the project's packages to bring them in line.",
            repair=install,
        )
    if not any(missing.values()) and not wrong:
        yield c.finding(
            Status.PASSED,
            "All declared Python packages are installed",
            "Every package is present in a version the project accepts.",
            evidence=[("Packages checked", len(declared)), ("Environment", venv.name)],
        )


@check(
    "project.python.consistency",
    "Installed Python packages are compatible",
    category=Category.PYTHON,
    topic=Topic.DEPENDENCIES,
    scope=ScanKind.PROJECT,
)
def consistency(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    py = ctx.facts.python
    venv = py.venv if py else None
    if venv is None or not venv.usable or not venv.packages:
        return
    # Markers must be judged for the project's Python, not the one running us.
    environment = {"extra": ""}
    if venv.version:
        environment["python_full_version"] = venv.version
        environment["python_version"] = ".".join(venv.version.split(".")[:2])
    problems: list[tuple[str, object]] = []
    for package in venv.packages.values():
        for text in package.requires:
            try:
                req = Requirement(text)
                if req.marker and not req.marker.evaluate(environment):
                    continue
            except (InvalidRequirement, UndefinedEnvironmentName):
                continue
            target = venv.packages.get(canonicalize_name(req.name))
            if target is None:
                problems.append((package.name, f"needs {req.name}, which isn't installed"))
            elif req.specifier and not req.specifier.contains(target.version, prereleases=True):
                problems.append(
                    (package.name, f"needs {req.name}{req.specifier}, has {target.version}")
                )
    if problems:
        yield c.finding(
            Status.WARNING,
            f"{plural(len(problems), 'installed package conflict')}",
            "Some installed packages don't have what they themselves require.",
            severity=Severity.MEDIUM,
            evidence=problems[:20],
            explanation=(
                "This usually happens when packages are installed one at a time, and a later one "
                "changes a version that an earlier one depended on."
            ),
            recommendation="Install all of the project's packages together so versions are chosen as a set.",
            docs_url="https://pip.pypa.io/en/stable/topics/dependency-resolution/",
            repair=RepairHint(kind="resolve_python_conflict", params={"venv": venv.name}),
        )
        return
    yield c.finding(
        Status.PASSED,
        "Installed Python packages are compatible",
        "Every installed package has the versions it needs.",
        evidence=[("Packages checked", len(venv.packages))],
    )


def _disjoint(first: str, second: str) -> bool:
    """True only when it's certain that no version fits both specs."""
    specs = SpecifierSet(f"{first},{second}")
    pins = [s.version for s in specs if s.operator == "==" and not s.version.endswith("*")]
    if pins:
        return not specs.contains(pins[0], prereleases=True)
    lower = [Version(s.version) for s in specs if s.operator in (">=", ">")]
    upper = [Version(s.version) for s in specs if s.operator in ("<", "<=")]
    return bool(lower and upper and max(lower) > min(upper))


@check(
    "project.python.declarations",
    "Package requirements agree",
    category=Category.PYTHON,
    topic=Topic.CONFIGURATION,
    scope=ScanKind.PROJECT,
)
def declarations(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    py = ctx.facts.python
    if py is None:
        return
    by_name: dict[str, list[Dependency]] = {}
    for dep in py.dependencies:
        by_name.setdefault(canonicalize_name(dep.name), []).append(dep)
    repeated = {name: deps for name, deps in by_name.items() if len(deps) > 1}
    if not repeated:
        return
    conflicts: list[tuple[str, object]] = []
    for name, deps in repeated.items():
        for a, b in pairwise(deps):
            try:
                clash = bool(a.spec and b.spec) and _disjoint(a.spec, b.spec)
            except InvalidSpecifier:
                continue
            if clash:
                conflicts.append((name, f"{a.spec} in {a.source}, but {b.spec} in {b.source}"))
    if conflicts:
        yield c.finding(
            Status.FAILED,
            f"{plural(len(conflicts), 'package has', 'packages have')} contradictory requirements",
            "No version can satisfy both declarations.",
            severity=Severity.HIGH,
            evidence=conflicts[:20],
            explanation="The installer will fail, or the result will depend on which file is used.",
            recommendation="Keep one declaration for each package, or make the versions overlap.",
            repair=RepairHint(kind="resolve_python_conflict", params={}),
        )
        return
    yield c.finding(
        Status.PASSED,
        "Repeated package requirements agree",
        "Packages declared in more than one place have compatible versions.",
        evidence=[("Declared more than once", listing(repeated))],
    )


@check(
    "project.python.lockfile",
    "Python lockfile matches the project",
    category=Category.PYTHON,
    topic=Topic.CONFIGURATION,
    scope=ScanKind.PROJECT,
)
def lockfile(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    py = ctx.facts.python
    if py is None or not py.lockfiles:
        return
    if len(py.lockfiles) > 1:
        yield c.finding(
            Status.WARNING,
            "The project has lockfiles from different tools",
            "It isn't clear which tool should install the project's packages.",
            key="multiple",
            severity=Severity.MEDIUM,
            evidence=[("Found", name) for name in py.lockfiles],
            explanation="Each tool only updates its own lockfile, so the others go out of date.",
            recommendation="Agree on one tool and remove the other lockfiles.",
            repair=RepairHint(kind="choose_lockfile", params={"files": py.lockfiles}),
        )
    for name, locked in py.locked.items():
        declared = [
            d
            for d in py.dependencies
            if d.source == "pyproject.toml" and not d.group.startswith("extra:")
        ]
        absent = sorted({d.name for d in declared if canonicalize_name(d.name) not in locked})
        if absent:
            yield c.finding(
                Status.WARNING,
                f"{name} is out of date",
                f"It doesn't include {listing(absent)}.",
                key=name,
                severity=Severity.MEDIUM,
                evidence=[("Not in the lockfile", package) for package in absent[:20]],
                explanation="Packages were added to pyproject.toml after the lockfile was made.",
                recommendation="Update the lockfile with the tool that created it.",
                repair=RepairHint(kind="sync_lockfile", params={"file": name}),
            )
        elif declared:
            yield c.finding(
                Status.PASSED,
                f"{name} includes every declared package",
                "Names were compared. Exact version resolution was not repeated.",
                key=name,
                evidence=[("Packages compared", len(declared))],
                confidence=Confidence.PROBABLE,
            )
