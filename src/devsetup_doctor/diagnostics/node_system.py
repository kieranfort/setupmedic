from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from devsetup_doctor.core.context import ScanContext
from devsetup_doctor.core.models import (
    Category,
    Finding,
    RepairHint,
    ScanKind,
    Severity,
    Status,
    ToolState,
    Topic,
)
from devsetup_doctor.core.registry import Check, check
from devsetup_doctor.diagnostics.lifecycle import node_eol
from devsetup_doctor.probes.runtimes import preferred_node

_SCHEDULE = "https://nodejs.org/en/about/previous-releases"


@check(
    "node.installed",
    "Node.js and npm work together",
    category=Category.NODE,
    topic=Topic.RUNTIME,
    scope=ScanKind.SYSTEM,
)
def installed(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    node, npm = ctx.tools["node"], ctx.tools["npm"]
    if node.state == ToolState.NOT_FOUND:
        yield c.finding(
            Status.NOT_APPLICABLE,
            "Node.js isn't installed",
            "That's fine unless you work on JavaScript or TypeScript projects.",
            docs_url="https://nodejs.org/en/download",
        )
        return
    if node.state != ToolState.INSTALLED:
        yield c.finding(
            Status.WARNING,
            "Node.js is installed but can't be used",
            node.note or "The node command doesn't work.",
            severity=Severity.MEDIUM,
            evidence=[("Found at", loc.path) for loc in node.locations],
            explanation="JavaScript tools fail when the `node` command can't start.",
            recommendation="Add its folder to PATH, or reinstall Node.js if it doesn't start.",
            repair=RepairHint(kind="path_add", params={"tool": "node"})
            if node.state == ToolState.NOT_ON_PATH
            else RepairHint(kind="install_node", params={"requirement": ""}),
        )
        return
    if npm.state != ToolState.INSTALLED:
        yield c.finding(
            Status.WARNING,
            "Node.js is installed without a working npm",
            npm.note or "The npm command wasn't found.",
            severity=Severity.MEDIUM,
            evidence=[("Node.js", node.path)],
            explanation="npm is normally included with Node.js. Some Linux packages split it out.",
            recommendation="Install npm, or reinstall Node.js from the official download.",
            docs_url="https://docs.npmjs.com/downloading-and-installing-node-js-and-npm",
        )
        return
    others = sorted({n.version for n in ctx.nodes if not n.default})
    yield c.finding(
        Status.PASSED,
        f"Node.js {node.version} and npm {npm.version} work",
        "Both commands start correctly.",
        evidence=[
            ("Node.js", node.path),
            ("npm", npm.path),
            ("Other versions", ", ".join(others) or "None found"),
        ],
    )


@check(
    "node.lifecycle",
    "Node.js version is supported",
    category=Category.NODE,
    topic=Topic.RUNTIME,
    scope=ScanKind.SYSTEM,
)
def lifecycle(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    version = ctx.node_version
    if not version:
        yield c.finding(Status.NOT_APPLICABLE, c.title, "No default Node.js was found.")
        return
    end = node_eol(version)
    if end is None:
        yield c.finding(
            Status.SKIPPED,
            "Support status of Node.js is unknown",
            "This version isn't in the bundled release schedule.",
            evidence=[("Node.js", version)],
            docs_url=_SCHEDULE,
        )
        return
    evidence = [("Node.js", version), ("Support ends", end.isoformat())]
    if end >= date.today():
        yield c.finding(
            Status.PASSED,
            f"Node.js {version} still gets security fixes",
            "This is a supported release.",
            evidence=evidence,
            docs_url=_SCHEDULE,
        )
        return
    supported = [n for n in ctx.nodes if (e := node_eol(n.version)) and e >= date.today()]
    newer = preferred_node(supported)
    if newer:
        evidence.append(("Supported version found", f"{newer.version} at {newer.path}"))
    yield c.finding(
        Status.WARNING,
        f"Node.js {version} is no longer supported",
        "It stopped receiving security fixes, and new tools may refuse to run on it.",
        severity=Severity.MEDIUM,
        evidence=evidence,
        explanation="Frameworks and build tools raise their minimum Node.js version over time.",
        recommendation=f"Switch to Node.js {newer.version}, which is already installed."
        if newer
        else "Move to a supported long-term support (LTS) release.",
        docs_url=_SCHEDULE,
        repair=RepairHint(
            kind="switch_node" if newer else "install_node",
            params={
                "requirement": "",
                "version": newer.version if newer else "",
                "path": newer.path if newer else "",
            },
        ),
    )
