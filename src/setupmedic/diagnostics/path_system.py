from __future__ import annotations

import os
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from setupmedic.core.context import ScanContext
from setupmedic.core.models import (
    Category,
    Finding,
    RepairHint,
    ScanKind,
    Severity,
    Status,
    ToolState,
    Topic,
)
from setupmedic.core.registry import Check, check
from setupmedic.diagnostics.common import plural

# macOS adds these itself and only creates the folders when it needs them.
_SYSTEM_MANAGED = ("/var/run/com.apple.security.cryptexd/", "/System/Cryptexes/")


@check(
    "path.entries",
    "PATH is well formed",
    category=Category.PATH,
    topic=Topic.TOOLING,
    scope=ScanKind.SYSTEM,
)
def entries(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    raw = ctx.env.path_entries
    if not raw:
        yield c.finding(
            Status.FAILED,
            "PATH is empty",
            "No commands can be found by name.",
            severity=Severity.HIGH,
            evidence=[("PATH entries", 0)],
            explanation="A shell startup file has probably overwritten PATH.",
            recommendation="Check your shell startup file for a line that replaces PATH.",
            repair=RepairHint(kind="path_clean", params={"entries": []}),
        )
        return
    malformed: list[tuple[str, object]] = []
    missing: list[tuple[str, object]] = []
    for entry in raw:
        if not entry:
            malformed.append(("Empty entry", "means “the current folder”"))
        elif entry.startswith("~"):
            malformed.append(("Unexpanded ~", entry))
        elif '"' in entry or "$" in entry or (ctx.env.os == "windows" and "%" in entry):
            malformed.append(("Unexpanded or quoted text", entry))
        elif not os.path.isabs(entry):
            malformed.append(("Relative folder", entry))
        elif Path(entry).is_file():
            malformed.append(("File, not a folder", entry))
        elif not Path(entry).exists() and not entry.startswith(_SYSTEM_MANAGED):
            missing.append(("Doesn't exist", entry))
    repeated: list[tuple[str, object]] = [
        ("Listed more than once", f"{entry} ({count} times)")
        for entry, count in Counter(e.rstrip("/\\") for e in raw if e).items()
        if count > 1
    ]
    if malformed:
        yield c.finding(
            Status.WARNING,
            f"PATH has {plural(len(malformed), 'malformed entry', 'malformed entries')}",
            "These entries don't work the way they were probably meant to.",
            key="malformed",
            severity=Severity.MEDIUM,
            evidence=malformed[:10],
            explanation=(
                "PATH entries must be full folder paths. Shortcuts such as ~ aren't expanded here, "
                "and relative or empty entries can run a program from whichever folder you're in."
            ),
            recommendation="Correct these entries in your shell startup file or system settings.",
            repair=RepairHint(
                kind="path_clean", params={"entries": [str(value) for _, value in malformed]}
            ),
        )
    if missing or repeated:
        notes = []
        if missing:
            verb = "exists" if len(missing) == 1 else "exist"
            notes.append(f"{plural(len(missing), 'folder')} no longer {verb}.")
        if repeated:
            notes.append(f"{plural(len(repeated), 'entry is', 'entries are')} repeated.")
        yield c.finding(
            Status.WARNING,
            "PATH has leftover entries",
            " ".join(notes),
            key="stale",
            severity=Severity.INFO,
            evidence=(missing + repeated)[:12],
            explanation="These are harmless, but they make PATH problems harder to follow.",
            recommendation="Tidy them up next time you edit your shell startup file.",
            repair=RepairHint(
                kind="path_clean",
                params={"entries": [str(value) for _, value in missing + repeated]},
            ),
        )
    if not malformed and not missing and not repeated:
        yield c.finding(
            Status.PASSED,
            "PATH is well formed",
            "Every entry is a full path to a folder that exists.",
            evidence=[("PATH entries", len(raw))],
        )


@check(
    "path.unreachable",
    "Installed tools are on PATH",
    category=Category.PATH,
    topic=Topic.TOOLING,
    scope=ScanKind.SYSTEM,
)
def unreachable(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    hidden = [t for t in ctx.tools.values() if t.state == ToolState.NOT_ON_PATH]
    for tool in hidden:
        where = tool.locations[0].path if tool.locations else ""
        app = tool.group == "editors" or where.endswith(".app")
        yield c.finding(
            Status.WARNING,
            f"{tool.name} is installed, but its command isn't",
            f"Typing the {tool.name} command in a terminal gives “command not found”.",
            key=tool.id,
            severity=Severity.INFO if app else Severity.MEDIUM,
            evidence=[("Found at", where)],
            explanation="Terminals only search the folders listed in PATH.",
            recommendation=f"Install the shell command from inside {tool.name}, if you want it."
            if app
            else "Add its folder to PATH.",
            docs_url=tool.homepage,
            repair=RepairHint(
                kind="editor_command" if app else "path_add", params={"tool": tool.id}
            ),
        )
    if not hidden:
        count = sum(t.state == ToolState.INSTALLED for t in ctx.tools.values())
        yield c.finding(
            Status.PASSED,
            "Every tool found is reachable",
            "No supported tools were found outside PATH.",
            evidence=[("Tools on PATH", count)],
        )


@check(
    "path.duplicates",
    "One version of each tool",
    category=Category.PATH,
    topic=Topic.TOOLING,
    scope=ScanKind.SYSTEM,
)
def duplicates(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    found = False
    for tool in ctx.tools.values():
        versions = {loc.version for loc in tool.locations if loc.version}
        if len(tool.locations) < 2 or len(versions) < 2:
            continue
        found = True
        yield c.finding(
            Status.WARNING,
            f"{len(versions)} versions of {tool.name} are on PATH",
            f"Version {tool.version} runs, because its folder comes first.",
            key=tool.id,
            severity=Severity.LOW,
            evidence=[
                (
                    "Runs" if loc.selected else "Hidden by it",
                    f"{loc.path} ({loc.version or 'unknown'})",
                )
                for loc in tool.locations
            ],
            explanation=(
                "This is common when a package manager installs its own copy. It only matters if "
                "you expected one of the others to run."
            ),
            recommendation="Check that the one marked “Runs” is the one you want.",
            repair=RepairHint(kind="path_order", params={"tool": tool.id}),
        )
    if not found:
        yield c.finding(
            Status.PASSED,
            "No competing tool versions",
            "Each supported tool has one version on PATH.",
            evidence=[
                ("Tools compared", sum(bool(t.locations) for t in ctx.tools.values())),
            ],
        )
