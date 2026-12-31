"""Vulnerability checks using scanners the user has already installed.

These send package names and versions to public databases, so they only run when
network checks are turned on. Source code and secrets are never sent.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from devsetup_doctor.core.context import ScanContext
from devsetup_doctor.core.models import (
    Category,
    Finding,
    RepairHint,
    ScanKind,
    Severity,
    Status,
    Topic,
)
from devsetup_doctor.core.registry import Check, check
from devsetup_doctor.diagnostics.common import listing, plural

_TIMEOUT = 90.0
_MAX_OUTPUT = 16 * 1024 * 1024
_OSV_LOCKFILES = (
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
    "uv.lock",
    "poetry.lock",
    "pdm.lock",
    "Pipfile.lock",
    "Cargo.lock",
    "go.mod",
)


def _site_packages(ctx: ScanContext) -> Path | None:
    venv = ctx.facts.python.venv if ctx.facts.python else None
    if venv is None or not venv.usable:
        return None
    for site in (*venv.path.glob("lib/python3.*/site-packages"), venv.path / "Lib/site-packages"):
        if site.is_dir():
            return site
    return None


def _report(c: Check, found: list[tuple[str, object]], tool: str, packages: int | None) -> Finding:
    if found:
        return c.finding(
            Status.FAILED,
            f"{plural(len(found), 'package has', 'packages have')} known vulnerabilities",
            f"Reported by {tool}.",
            severity=Severity.CRITICAL,
            evidence=found[:30],
            explanation="Security problems have been published for these exact versions. Whether they "
            "affect you depends on how the project uses the package.",
            recommendation="Update these packages one at a time and test after each change.",
            docs_url="https://osv.dev/",
            repair=RepairHint(
                kind="upgrade_vulnerable", params={"packages": [name for name, _ in found[:30]]}
            ),
        )
    return c.finding(
        Status.PASSED,
        "No known vulnerabilities were reported",
        f"{tool} found no published problems for these package versions.",
        evidence=[("Scanner", tool)]
        + ([("Packages checked", str(packages))] if packages is not None else []),
    )


@check(
    "security.python_packages",
    "Python packages have no known vulnerabilities",
    category=Category.SECURITY,
    topic=Topic.SECURITY,
    scope=ScanKind.PROJECT,
    network=True,
)
def python_packages(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    if ctx.facts.python is None:
        return
    site = _site_packages(ctx)
    if site is None:
        yield c.finding(Status.SKIPPED, c.title, "There's no working virtual environment to check.")
        return
    tool = ctx.env.which("pip-audit")
    if tool is None:
        yield c.finding(
            Status.SKIPPED,
            "pip-audit isn't installed",
            "Python packages weren't checked for vulnerabilities.",
            recommendation="Install pip-audit if you want this check.",
            docs_url="https://pypi.org/project/pip-audit/",
        )
        return
    result = ctx.runner.run(
        [tool, "--path", site, "--format", "json", "--progress-spinner", "off"],
        timeout=_TIMEOUT,
        max_output=_MAX_OUTPUT,
    )
    try:
        packages: list[dict[str, Any]] = json.loads(result.stdout)["dependencies"]
        found: list[tuple[str, object]] = [
            (p["name"], f"{p['version']}: {listing((v['id'] for v in p['vulns']), 4)}")
            for p in packages
            if p.get("vulns")
        ]
    except (ValueError, KeyError, TypeError):
        yield c.finding(
            Status.SKIPPED,
            "pip-audit didn't finish",
            "It gave no usable result. You may be offline.",
            evidence=[("Outcome", result.outcome)],
        )
        return
    yield _report(c, found, "pip-audit", len(packages))


@check(
    "security.lockfiles",
    "Locked packages have no known vulnerabilities",
    category=Category.SECURITY,
    topic=Topic.SECURITY,
    scope=ScanKind.PROJECT,
    network=True,
)
def lockfiles(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    present = [ctx.facts.root / n for n in _OSV_LOCKFILES if ctx.facts.files.exists(n)]
    if not present:
        return
    tool = ctx.env.which("osv-scanner")
    if tool is None:
        yield c.finding(
            Status.SKIPPED,
            "OSV-Scanner isn't installed",
            "Lockfiles weren't checked for vulnerabilities.",
            recommendation="Install OSV-Scanner if you want this check.",
            docs_url="https://google.github.io/osv-scanner/installation/",
        )
        return
    result = ctx.runner.run(
        [tool, "scan", "--format", "json", *(f"--lockfile={path}" for path in present)],
        timeout=_TIMEOUT,
        max_output=_MAX_OUTPUT,
    )
    # Exit code 0 means clean and 1 means vulnerabilities; others are errors.
    try:
        if result.returncode not in (0, 1):
            raise ValueError
        data = json.loads(result.stdout)
        found: list[tuple[str, object]] = []
        for source in data.get("results") or []:
            for package in source.get("packages") or []:
                ids = [v["id"] for v in package.get("vulnerabilities") or []]
                if ids:
                    info = package["package"]
                    found.append((info["name"], f"{info['version']}: {listing(ids, 4)}"))
    except (ValueError, KeyError, TypeError, AttributeError):
        yield c.finding(
            Status.SKIPPED,
            "OSV-Scanner didn't finish",
            "It gave no usable result. You may be offline.",
            evidence=[("Outcome", result.outcome)],
        )
        return
    yield _report(c, found, "OSV-Scanner", None)
