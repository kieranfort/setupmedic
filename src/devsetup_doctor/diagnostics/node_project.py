from __future__ import annotations

from collections.abc import Iterable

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
from devsetup_doctor.diagnostics.common import listing, plural
from devsetup_doctor.probes.runtimes import preferred_node
from devsetup_doctor.project import semver
from devsetup_doctor.project.analyzers.node import LOCKFILES

_NPM_CI = "https://docs.npmjs.com/cli/commands/npm-ci"


@check(
    "project.node.version",
    "Node.js version meets the project's requirement",
    category=Category.NODE,
    topic=Topic.RUNTIME,
    scope=ScanKind.PROJECT,
)
def version_requirement(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    node = ctx.facts.node
    if node is None:
        return
    version = ctx.node_version
    evidence: list[tuple[str, object]] = [
        (f"Required by {r.source}", r.spec) for r in node.constraints
    ]
    evidence.append(("Node.js in use", version or "Not found"))
    if not version:
        yield c.finding(
            Status.FAILED,
            "Node.js isn't available",
            "This project needs Node.js, but the `node` command doesn't work.",
            severity=Severity.HIGH,
            evidence=evidence,
            explanation="JavaScript build tools and servers all run on Node.js.",
            recommendation="Install Node.js.",
            docs_url="https://nodejs.org/en/download",
            repair=RepairHint(
                kind="install_node",
                params={"requirement": node.constraints[0].spec if node.constraints else ""},
            ),
        )
        return
    if not node.constraints:
        yield c.finding(
            Status.NOT_APPLICABLE,
            "The project doesn't state a Node.js version",
            "There's no requirement to compare with.",
            evidence=evidence,
        )
        return
    results = {r: semver.satisfies(version, r.spec) for r in node.constraints}
    failed = [r for r, ok in results.items() if ok is False]
    if not failed:
        unknown = [r for r, ok in results.items() if ok is None]
        yield c.finding(
            Status.SKIPPED if unknown else Status.PASSED,
            "The Node.js requirement couldn't be interpreted"
            if unknown
            else f"Node.js {version} meets the requirement",
            "It isn't a recognised version range."
            if unknown
            else "The version in use is compatible.",
            evidence=evidence,
        )
        return
    match = preferred_node(
        n for n in ctx.nodes if all(semver.satisfies(n.version, r.spec) for r in node.constraints)
    )
    if match:
        evidence.append(("Compatible version found", f"{match.version} at {match.path}"))
    yield c.finding(
        Status.FAILED,
        f"Node.js {version} doesn't meet the requirement",
        f"{failed[0].source} asks for {failed[0].spec}.",
        severity=Severity.HIGH,
        evidence=evidence,
        explanation=(
            "The project may use features this version doesn't have, and some package managers "
            "refuse to install with an “Unsupported engine” error."
        ),
        recommendation=f"Switch to Node.js {match.version}, which is already installed."
        if match
        else "Install a compatible Node.js version alongside this one.",
        docs_url="https://docs.npmjs.com/cli/configuring-npm/package-json#engines",
        repair=RepairHint(
            kind="switch_node" if match else "install_node",
            params={
                "requirement": failed[0].spec,
                "version": match.version if match else "",
                "path": match.path if match else "",
            },
        ),
    )


@check(
    "project.node.version_conflict",
    "Node.js version requirements agree",
    category=Category.NODE,
    topic=Topic.CONFIGURATION,
    scope=ScanKind.PROJECT,
)
def version_conflict(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    node = ctx.facts.node
    if node is None or len(node.constraints) < 2:
        return
    evidence = [(r.source, r.spec) for r in node.constraints]
    candidates = [f"{major}.{minor}.99" for major in range(0, 60) for minor in range(0, 40)]
    for item in node.constraints:  # Exact pins such as 20.11.1.
        if semver.parse_version(item.spec):
            candidates.append(item.spec)
    if any(all(semver.satisfies(v, r.spec) for r in node.constraints) for v in candidates):
        yield c.finding(
            Status.PASSED,
            "Node.js version requirements agree",
            "At least one Node.js version satisfies every file.",
            evidence=evidence,
        )
        return
    engines = next((r for r in node.constraints if r.source == "package.json"), None)
    pin = next((r for r in node.constraints if r.source in (".nvmrc", ".node-version")), None)
    fit = engines and next(
        (n for n in ctx.nodes if semver.satisfies(n.version, engines.spec)), None
    )
    one_pin = sum(r.source in (".nvmrc", ".node-version") for r in node.constraints) == 1
    yield c.finding(
        Status.FAILED,
        "The project asks for conflicting Node.js versions",
        "No single Node.js version can satisfy all of these files.",
        severity=Severity.HIGH,
        evidence=evidence,
        explanation="Version managers read one file and npm reads another, so they'll disagree.",
        recommendation="Decide which version is right, then make the files match.",
        repair=RepairHint(
            kind="pin_version_file" if fit and pin and one_pin else "version_conflict",
            params={
                "file": pin.source if pin else "",
                "version": fit.version.split(".")[0] if fit else "",
                "requirement": engines.spec if engines else "",
                "language": "Node.js",
            },
        ),
    )


@check(
    "project.node.package_manager",
    "One package manager is in use",
    category=Category.NODE,
    topic=Topic.CONFIGURATION,
    scope=ScanKind.PROJECT,
)
def package_manager(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    node = ctx.facts.node
    if node is None:
        return
    managers = {LOCKFILES[name] for name in node.lockfiles}
    evidence: list[tuple[str, object]] = [
        ("Lockfile", f"{name} ({LOCKFILES[name]})") for name in node.lockfiles
    ]
    if node.declared_manager:
        evidence.append(("packageManager field", node.declared_manager))
        managers.add(node.manager)
    if len(managers) > 1:
        yield c.finding(
            Status.WARNING,
            "The project mixes package managers",
            f"Files from {listing(sorted(managers))} are present.",
            key="mixed",
            severity=Severity.MEDIUM,
            evidence=evidence,
            explanation=(
                "Each package manager installs from its own lockfile. Using a different one from "
                "your team can give you different package versions."
            ),
            recommendation="Keep the lockfile for the tool your team uses and remove the others.",
            docs_url="https://nodejs.org/api/packages.html#packagemanager",
            repair=RepairHint(kind="choose_lockfile", params={"files": node.lockfiles}),
        )
    elif node.lockfiles:
        yield c.finding(
            Status.PASSED,
            f"{node.manager} is the only package manager in use",
            "The lockfile and configuration agree.",
            key="mixed",
            evidence=evidence,
        )
    tool = ctx.tools.get(node.manager.lower())
    if tool is None:
        return
    if tool.state != ToolState.INSTALLED:
        yield c.finding(
            Status.FAILED if node.lockfiles or node.declared_manager else Status.WARNING,
            f"{node.manager} is needed but isn't available",
            f"The project uses {node.manager} to install its packages.",
            key="installed",
            topic=Topic.TOOLING,
            severity=Severity.HIGH,
            evidence=[
                ("Detected from", node.manager_evidence),
                ("Command", tool.note or "Not found"),
            ],
            explanation="Its packages can't be installed from the lockfile without this tool.",
            recommendation=f"Install {node.manager}.",
            docs_url=tool.homepage,
            repair=RepairHint(kind="install_tool", params={"tool": tool.id}),
        )
        return
    yield c.finding(
        Status.PASSED,
        f"{node.manager} {tool.version} is installed",
        "The project's package manager is available.",
        key="installed",
        topic=Topic.TOOLING,
        evidence=[("Detected from", node.manager_evidence), ("Executable", tool.path)],
    )


@check(
    "project.node.lockfile",
    "Lockfile matches package.json",
    category=Category.NODE,
    topic=Topic.DEPENDENCIES,
    scope=ScanKind.PROJECT,
)
def lockfile(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    node = ctx.facts.node
    if node is None or not node.dependencies:
        return
    if not node.lockfiles:
        yield c.finding(
            Status.WARNING,
            "The project has no lockfile",
            "Each install can choose different package versions.",
            severity=Severity.LOW,
            evidence=[("Looked for", listing(LOCKFILES))],
            explanation="A lockfile records exact versions, so everyone installs the same packages.",
            recommendation="Install the packages once and commit the lockfile it creates.",
            docs_url="https://docs.npmjs.com/cli/configuring-npm/package-lock-json",
            repair=RepairHint(kind="install_node_deps", params={}),
        )
        return
    if node.lock_root is None:
        yield c.finding(
            Status.SKIPPED,
            "Lockfile contents weren't compared",
            "Detailed comparison is only supported for package-lock.json version 2 and later.",
            evidence=[("Lockfile", listing(node.lockfiles))],
        )
        return
    declared = {d.name: d.spec for d in node.dependencies}
    differences: list[tuple[str, object]] = []
    for name, spec in declared.items():
        if name not in node.lock_root:
            differences.append((name, "in package.json, but not in the lockfile"))
        elif node.lock_root[name] != spec:
            differences.append(
                (name, f"{spec} in package.json, {node.lock_root[name]} in the lockfile")
            )
    differences += [
        (name, "in the lockfile, but not in package.json")
        for name in node.lock_root
        if name not in declared
    ]
    if differences:
        yield c.finding(
            Status.FAILED,
            "The lockfile doesn't match package.json",
            f"{plural(len(differences), 'package differs', 'packages differ')} between the two files.",
            severity=Severity.MEDIUM,
            evidence=differences[:20],
            explanation="package.json was edited by hand or merged without updating the lockfile. "
            "`npm ci` refuses to install in this state.",
            recommendation="Run `npm install` once to update the lockfile, then review the change.",
            docs_url=_NPM_CI,
            repair=RepairHint(kind="sync_lockfile", params={"file": "package-lock.json"}),
        )
        return
    yield c.finding(
        Status.PASSED,
        "The lockfile matches package.json",
        "Both files declare the same packages and version ranges.",
        evidence=[("Packages compared", len(declared))],
    )


@check(
    "project.node.modules",
    "Node packages are installed",
    category=Category.NODE,
    topic=Topic.DEPENDENCIES,
    scope=ScanKind.PROJECT,
)
def modules(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    node = ctx.facts.node
    if node is None:
        return
    if not node.dependencies:
        yield c.finding(
            Status.NOT_APPLICABLE, "No Node packages are declared", "There's nothing to install."
        )
        return
    if node.uses_pnp or (node.in_workspace and not node.has_node_modules):
        yield c.finding(
            Status.SKIPPED,
            "Packages are stored outside this folder",
            "Yarn Plug'n'Play and workspaces keep packages elsewhere, so they weren't checked.",
        )
        return
    install = RepairHint(kind="install_node_deps", params={})
    if not node.has_node_modules:
        yield c.finding(
            Status.FAILED,
            "The project's packages haven't been installed",
            f"There's no node_modules folder, but {plural(len(node.dependencies), 'package is', 'packages are')} declared.",
            key="missing",
            severity=Severity.HIGH,
            evidence=[
                ("node_modules", "Not found"),
                ("Declared packages", listing(d.name for d in node.dependencies)),
            ],
            explanation="node_modules is normally left out of version control, so a fresh copy of "
            "a project never includes it.",
            recommendation=f"Install the packages with {node.manager}.",
            docs_url=_NPM_CI,
            repair=install,
        )
        return
    required = [d for d in node.dependencies if d.group != "optional"]
    missing = [d for d in required if d.name not in node.installed]
    wrong = [
        (d, node.installed[d.name]["version"])
        for d in required
        if d.name in node.installed
        and semver.satisfies(node.installed[d.name]["version"], d.spec) is False
    ]
    if missing:
        yield c.finding(
            Status.FAILED,
            f"{plural(len(missing), 'package is', 'packages are')} missing from node_modules",
            f"Missing: {listing(d.name for d in missing)}.",
            key="missing",
            severity=Severity.HIGH,
            evidence=[(d.name, f"{d.spec} ({d.group})") for d in missing[:20]],
            explanation="Importing one of these fails with “Cannot find module”. They were probably "
            "added after you last installed.",
            recommendation=f"Install the packages again with {node.manager}.",
            repair=install,
        )
    if wrong:
        yield c.finding(
            Status.WARNING,
            f"{plural(len(wrong), 'Node package has', 'Node packages have')} the wrong version",
            "The installed versions are outside the ranges in package.json.",
            key="version",
            severity=Severity.MEDIUM,
            evidence=[(d.name, f"needs {d.spec}, has {v}") for d, v in wrong[:20]],
            explanation="package.json changed after these packages were installed.",
            recommendation=f"Install the packages again with {node.manager}.",
            repair=install,
        )
    if not missing and not wrong:
        yield c.finding(
            Status.PASSED,
            "All declared Node packages are installed",
            "Each package is in node_modules in a version the project accepts.",
            key="missing",
            evidence=[("Packages checked", len(required))],
        )


@check(
    "project.node.compatibility",
    "Installed Node packages are compatible",
    category=Category.NODE,
    topic=Topic.DEPENDENCIES,
    scope=ScanKind.PROJECT,
)
def compatibility(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    node = ctx.facts.node
    if node is None or not node.installed:
        return
    peers: list[tuple[str, object]] = []
    engines: list[tuple[str, object]] = []
    for name, package in node.installed.items():
        for peer, spec in package["peerDependencies"].items():
            meta = package["peerDependenciesMeta"].get(peer)
            optional = isinstance(meta, dict) and meta.get("optional") is True
            other = node.installed.get(peer)
            if other and semver.satisfies(other["version"], str(spec)) is False:
                peers.append((name, f"needs {peer} {spec}, has {other['version']}"))
            elif (
                not other
                and not optional
                and not (ctx.facts.root / "node_modules" / peer / "package.json").is_file()
            ):
                peers.append((name, f"needs {peer} {spec}, which isn't installed"))
        engine = package["engines"].get("node")
        if (
            isinstance(engine, str)
            and ctx.node_version
            and semver.satisfies(ctx.node_version, engine) is False
        ):
            engines.append((name, f"needs Node.js {engine}"))
    if peers:
        yield c.finding(
            Status.WARNING,
            f"{plural(len(peers), 'peer dependency problem')}",
            "Some packages expect a different version of a package they share with the project.",
            key="peers",
            severity=Severity.MEDIUM,
            confidence=Confidence.PROBABLE,
            evidence=peers[:20],
            explanation="Plugins declare which version of their host they work with. A mismatch "
            "causes npm's ERESOLVE error, or failures while running.",
            recommendation="Choose versions whose requirements overlap.",
            docs_url="https://docs.npmjs.com/cli/configuring-npm/package-json#peerdependencies",
            repair=RepairHint(kind="resolve_node_conflict", params={}),
        )
    if engines:
        yield c.finding(
            Status.WARNING,
            f"{plural(len(engines), 'package needs', 'packages need')} a different Node.js",
            f"You're using Node.js {ctx.node_version}.",
            key="engines",
            topic=Topic.RUNTIME,
            severity=Severity.HIGH,
            evidence=engines[:20],
            explanation="These packages use features that your Node.js version doesn't support, so "
            "they may crash on startup.",
            recommendation="Switch to a Node.js version these packages accept.",
            repair=RepairHint(
                kind="install_node",
                params={"requirement": str(engines[0][1]).removeprefix("needs Node.js ")},
            ),
        )
    if not peers and not engines:
        yield c.finding(
            Status.PASSED,
            "Installed Node packages are compatible",
            "Direct dependencies accept each other's versions and your Node.js version.",
            evidence=[("Packages checked", len(node.installed))],
        )
