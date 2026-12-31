from __future__ import annotations

import os
import re
from collections.abc import Iterable
from datetime import date

from devsetup_doctor.core.context import ScanContext
from devsetup_doctor.core.models import (
    Category,
    Confidence,
    Finding,
    RepairHint,
    ScanKind,
    Severity,
    Status,
    ToolState,
    Topic,
)
from devsetup_doctor.core.registry import Check, check
from devsetup_doctor.diagnostics.lifecycle import python_eol

_VERSIONS_URL = "https://devguide.python.org/versions/"


@check(
    "python.installed",
    "Python is available",
    category=Category.PYTHON,
    topic=Topic.RUNTIME,
    scope=ScanKind.SYSTEM,
)
def installed(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    default = ctx.default_python
    if default is None:
        others = [p for p in ctx.pythons if not p.on_path]
        yield c.finding(
            Status.WARNING,
            "Python isn't available on PATH",
            "Running `python3` in a terminal won't start a working Python.",
            severity=Severity.MEDIUM,
            evidence=[("Found elsewhere", p.path) for p in others[:3]]
            or [("Searched", "PATH and common install locations")],
            explanation="Python commands and tools only work when an interpreter is on PATH.",
            recommendation="Install Python if you write Python code. Otherwise ignore this.",
            docs_url="https://www.python.org/downloads/",
            repair=RepairHint(kind="install_python", params={"requirement": ""}),
        )
        return
    yield c.finding(
        Status.PASSED,
        f"Python {default.version} is the default",
        "This is the interpreter that runs when you type its name in a terminal.",
        evidence=[
            ("Executable", default.path),
            ("Version", default.version),
            (
                "Other versions",
                ", ".join(sorted({p.version for p in ctx.pythons if p is not default}))
                or "None found",
            ),
        ],
    )


@check(
    "python.lifecycle",
    "Python version is supported",
    category=Category.PYTHON,
    topic=Topic.RUNTIME,
    scope=ScanKind.SYSTEM,
)
def lifecycle(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    default = ctx.default_python
    if default is None:
        yield c.finding(Status.NOT_APPLICABLE, c.title, "No default Python was found.")
        return
    end = python_eol(default.version)
    evidence: list[tuple[str, object]] = [("Default Python", default.version)]
    if end is None:
        yield c.finding(
            Status.SKIPPED,
            "Support status of the default Python is unknown",
            "This version isn't in the bundled release schedule.",
            evidence=evidence,
            docs_url=_VERSIONS_URL,
        )
        return
    evidence.append(("Support ends", end.isoformat()))
    if end >= date.today():
        yield c.finding(
            Status.PASSED,
            f"Python {default.version} still gets security fixes",
            "The default interpreter is a supported release.",
            evidence=evidence,
            docs_url=_VERSIONS_URL,
        )
        return
    newer = [p for p in ctx.pythons if (e := python_eol(p.version)) and e >= date.today()]
    evidence += [("Supported version found", f"{p.version} at {p.path}") for p in newer[:2]]
    yield c.finding(
        Status.WARNING,
        f"The default Python ({default.version}) is no longer supported",
        "It stopped receiving security fixes, and newer packages may refuse to install on it.",
        severity=Severity.MEDIUM,
        evidence=evidence,
        explanation=(
            "Package authors drop old Python versions soon after support ends. pip then installs "
            "outdated releases or fails with “No matching distribution found”."
        ),
        recommendation=(
            f"Use Python {newer[0].version}, which is already installed, for new projects."
            if newer
            else "Install a supported Python alongside this one."
        ),
        docs_url=_VERSIONS_URL,
        repair=RepairHint(
            kind="switch_python" if newer else "install_python",
            params={"requirement": "", "path": newer[0].path if newer else ""},
        ),
    )


@check(
    "python.command",
    "Python commands agree",
    category=Category.PYTHON,
    topic=Topic.RUNTIME,
    scope=ScanKind.SYSTEM,
)
def command(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    default = ctx.default_python
    if default is None:
        yield c.finding(Status.NOT_APPLICABLE, c.title, "No default Python was found.")
        return
    python, python3 = ctx.env.which("python"), ctx.env.which("python3")
    if python is None or python3 is None:
        present = "python3" if python3 else "python"
        yield c.finding(
            Status.PASSED,
            f"Use `{present}` to start Python",
            f"Only `{present}` exists on this machine, which is normal for "
            f"{'macOS and Linux' if python3 else 'Windows'}.",
            evidence=[(present, python3 or python)],
        )
        return
    versions = {
        name: next(
            (p for p in ctx.pythons if os.path.realpath(p.path) == os.path.realpath(path)), None
        )
        for name, path in (("python", python), ("python3", python3))
    }
    first, second = versions["python"], versions["python3"]
    evidence = [("python", python), ("python3", python3)]
    if first and second and first.version != second.version:
        yield c.finding(
            Status.WARNING,
            "`python` and `python3` start different versions",
            f"`python` is {first.version}, but `python3` is {second.version}.",
            severity=Severity.LOW,
            evidence=evidence,
            explanation="Packages installed with one of them won't be visible to the other.",
            recommendation="Work inside a virtual environment, where both names are the same.",
            repair=RepairHint(kind="environment_selection"),
        )
        return
    yield c.finding(
        Status.PASSED,
        "`python` and `python3` start the same version",
        "Either name can be used.",
        evidence=evidence,
    )


@check(
    "python.pip",
    "pip belongs to the default Python",
    category=Category.PYTHON,
    topic=Topic.ENVIRONMENT,
    scope=ScanKind.SYSTEM,
)
def pip_association(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    default, pip = ctx.default_python, ctx.tools["pip"]
    if default is None:
        yield c.finding(Status.NOT_APPLICABLE, c.title, "No default Python was found.")
        return
    if pip.state != ToolState.INSTALLED or not pip.path:
        yield c.finding(
            Status.PASSED if default.has_pip else Status.WARNING,
            "pip is available through Python"
            if default.has_pip
            else "The default Python has no pip",
            "There is no working `pip` command, but `python3 -m pip` works."
            if default.has_pip
            else "Packages can't be installed with the default interpreter.",
            severity=Severity.INFO if default.has_pip else Severity.LOW,
            evidence=[("Python", default.path), ("pip module", "yes" if default.has_pip else "no")],
            recommendation=""
            if default.has_pip
            else "Create a virtual environment for each project, or use uv.",
            docs_url="https://pip.pypa.io/en/stable/installation/",
        )
        return
    match = re.search(r" from (.+?) \(python (\d+\.\d+)\)", pip.version_output)
    if not match:
        yield c.finding(
            Status.SKIPPED,
            c.title,
            "pip didn't report which Python it belongs to.",
            evidence=[("pip", pip.path)],
        )
        return
    minor = ".".join(default.version.split(".")[:2])
    evidence = [
        ("pip", f"{pip.path} (Python {match[2]})"),
        ("Python", f"{default.path} ({default.version})"),
    ]
    if match[2] == minor:
        yield c.finding(
            Status.PASSED,
            f"pip installs into Python {match[2]}",
            "The pip command and the default Python have matching versions.",
            evidence=evidence,
        )
        return
    yield c.finding(
        Status.WARNING,
        f"pip installs into Python {match[2]}, not {minor}",
        "The `pip` command belongs to a different Python from the one that runs your code.",
        severity=Severity.MEDIUM,
        evidence=evidence,
        explanation=(
            "This is a common cause of ModuleNotFoundError straight after a successful "
            "`pip install`: the package went into the other interpreter."
        ),
        recommendation="Use `python3 -m pip` so pip always matches the interpreter.",
        docs_url="https://packaging.python.org/en/latest/tutorials/installing-packages/",
        repair=RepairHint(kind="environment_selection"),
    )


@check(
    "python.active_environment",
    "Active virtual environment works",
    category=Category.PYTHON,
    topic=Topic.ENVIRONMENT,
    scope=ScanKind.SYSTEM,
)
def active_environment(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    active = ctx.env.virtual_env
    if not active:
        conda = ctx.env.conda_prefix
        yield c.finding(
            Status.PASSED if conda else Status.NOT_APPLICABLE,
            "A Conda environment is active" if conda else "No virtual environment is active",
            "Conda controls which Python is used in this terminal."
            if conda
            else "That's expected unless you activated one in this terminal.",
            evidence=[("Conda environment", conda)] if conda else [],
        )
        return
    folder = "Scripts" if ctx.env.os == "windows" else "bin"
    own = ctx.env.find_in(ctx.env.home / active / folder, "python")
    if own is None:
        yield c.finding(
            Status.FAILED,
            "The active virtual environment is broken",
            "This terminal points to an environment whose Python no longer exists.",
            severity=Severity.HIGH,
            evidence=[("VIRTUAL_ENV", active)],
            explanation="The folder was probably moved or deleted after it was activated.",
            recommendation="Run `deactivate`, or open a new terminal.",
            repair=RepairHint(kind="environment_selection"),
        )
        return
    selected = ctx.env.which("python")
    if selected and os.path.realpath(selected.parent) != os.path.realpath(own.parent):
        yield c.finding(
            Status.WARNING,
            "The active environment isn't the one being used",
            "Another Python comes before the active environment on PATH.",
            severity=Severity.MEDIUM,
            confidence=Confidence.PROBABLE,
            evidence=[("Active environment", active), ("`python` runs", selected)],
            explanation="A shell startup file probably changes PATH after activation.",
            recommendation="Deactivate it and activate it again.",
            repair=RepairHint(kind="environment_selection"),
        )
        return
    yield c.finding(
        Status.PASSED,
        "The active virtual environment works",
        "`python` runs from the active environment.",
        evidence=[("Active environment", active)],
    )
