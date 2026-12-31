from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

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
from devsetup_doctor.core.process import CommandResult
from devsetup_doctor.core.registry import Check, check
from devsetup_doctor.diagnostics.common import listing, plural
from devsetup_doctor.project.files import is_env_file


def _git(ctx: ScanContext, *args: str) -> CommandResult | None:
    """Run a read-only git command inside the project.

    A repository's own config can name programs for git to run, so the settings
    that do that are switched off.
    """
    git = ctx.tools["git"]
    if git.state != ToolState.INSTALLED or not git.path:
        return None
    return ctx.runner.run(
        [
            git.path,
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "core.pager=cat",
            *args,
        ],
        cwd=ctx.facts.root,
    )


def _in_repository(ctx: ScanContext) -> bool | None:
    result = _git(ctx, "rev-parse", "--is-inside-work-tree")
    if result is None or result.outcome in ("timeout", "error"):
        return None
    return result.ok and result.stdout.strip() == "true"


@check(
    "project.git.repository",
    "Project is a Git repository",
    category=Category.GIT,
    topic=Topic.VERSION_CONTROL,
    scope=ScanKind.PROJECT,
)
def repository(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    inside = _in_repository(ctx)
    if inside is None:
        yield c.finding(Status.SKIPPED, c.title, "Git isn't available, so this wasn't checked.")
        return
    if not inside:
        if (ctx.facts.root / ".git").exists():
            yield c.finding(
                Status.WARNING,
                "Git can't open this repository",
                "There's a .git folder, but Git refuses to use it.",
                severity=Severity.MEDIUM,
                confidence=Confidence.PROBABLE,
                evidence=[(".git", "present"), ("git rev-parse", "failed")],
                explanation="Git does this when the folder belongs to another user, or is damaged.",
                recommendation="Run `git status` in the project to see Git's own explanation.",
                docs_url="https://git-scm.com/docs/git-config#Documentation/git-config.txt-safedirectory",
            )
            return
        yield c.finding(
            Status.NOT_APPLICABLE,
            "The project isn't in a Git repository",
            "Git checks don't apply.",
        )
        return
    evidence: list[tuple[str, object]] = [("Inside a repository", "yes")]
    git_dir = _git(ctx, "rev-parse", "--absolute-git-dir")
    directory = Path(git_dir.stdout.strip()) if git_dir and git_dir.ok else None
    unfinished = [
        label
        for marker, label in (
            ("MERGE_HEAD", "merge"),
            ("rebase-merge", "rebase"),
            ("rebase-apply", "rebase"),
            ("CHERRY_PICK_HEAD", "cherry-pick"),
        )
        if directory and (directory / marker).exists()
    ]
    if unfinished:
        yield c.finding(
            Status.WARNING,
            f"A Git {unfinished[0]} is unfinished",
            "Files may still contain conflict markers, which break most programs.",
            severity=Severity.MEDIUM,
            evidence=[("In progress", unfinished[0])],
            explanation="Git stopped partway because it needed you to resolve a conflict.",
            recommendation=f"Finish it with `git {unfinished[0]} --continue`, or undo it with "
            f"`git {unfinished[0]} --abort`.",
            docs_url="https://git-scm.com/book/en/v2/Git-Branching-Basic-Branching-and-Merging",
        )
        return
    yield c.finding(
        Status.PASSED,
        "The project is in a Git repository",
        "No merge or rebase is in progress.",
        evidence=evidence,
    )


@check(
    "project.git.tracked_secrets",
    "Environment files aren't committed",
    category=Category.SECURITY,
    topic=Topic.SECURITY,
    scope=ScanKind.PROJECT,
)
def tracked_secrets(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    if not _in_repository(ctx):
        return
    result = _git(
        ctx, "ls-files", "-z", "--", ":(glob)**/.env", ":(glob)**/.env.*", ":(glob)**/.envrc"
    )
    if result is None or not result.ok:
        yield c.finding(Status.SKIPPED, c.title, "Git couldn't list the tracked files.")
        return
    tracked = [p for p in result.stdout.split("\0") if p and is_env_file(p.rsplit("/", 1)[-1])]
    if tracked:
        yield c.finding(
            Status.FAILED,
            f"{plural(len(tracked), 'environment file is', 'environment files are')} tracked by Git",
            "Anyone with access to the repository can read what's in them.",
            severity=Severity.CRITICAL,
            evidence=[("Tracked file", path) for path in tracked[:20]],
            explanation="Files like .env usually hold passwords and API keys. Their contents weren't "
            "read, so check whether these hold anything private.",
            recommendation="Stop tracking them, then replace any secrets they contained.",
            docs_url="https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository",
            repair=RepairHint(kind="untrack_env", params={"files": tracked[:20]}),
        )
        return
    yield c.finding(
        Status.PASSED,
        "No environment files are tracked by Git",
        "Git isn't tracking any .env files.",
        evidence=[("Tracked .env files", 0)],
    )


def _ignorable(ctx: ScanContext) -> list[str]:
    """Generated or private paths this project has, or will have once set up."""
    facts = ctx.facts
    paths: list[str] = []
    if facts.python:
        paths += [f"{v.name}/" for v in facts.python.venvs] or [".venv/"]
        paths.append("__pycache__/")
    if facts.node:
        paths.append("node_modules/")
    if facts.env_files or facts.env_templates:
        paths.append(".env")
    return paths


@check(
    "project.git.ignore",
    "Generated files are ignored",
    category=Category.GIT,
    topic=Topic.VERSION_CONTROL,
    scope=ScanKind.PROJECT,
)
def ignore_rules(c: Check, ctx: ScanContext) -> Iterable[Finding]:
    paths = _ignorable(ctx)
    if not paths or not _in_repository(ctx):
        return
    missing: list[str] = []
    for path in paths:
        # --no-index answers from the rules alone, even for tracked files.
        result = _git(ctx, "check-ignore", "-q", "--no-index", "--", path)
        if result is None or result.returncode not in (0, 1):
            yield c.finding(Status.SKIPPED, c.title, "Git couldn't evaluate the ignore rules.")
            return
        # A venv ignores itself with a .gitignore inside, which this doesn't see.
        if result.returncode == 1 and not (ctx.facts.root / path / ".gitignore").is_file():
            missing.append(path)
    if missing:
        secret = ".env" in missing
        verb = "isn't" if len(missing) == 1 else "aren't"
        yield c.finding(
            Status.WARNING,
            f"{listing(missing)} {verb} ignored by Git",
            "These could be committed by accident.",
            severity=Severity.MEDIUM if secret else Severity.LOW,
            evidence=[("Not ignored", path) for path in missing],
            explanation="Installed packages are large and specific to your machine"
            + (", and .env files often contain secrets." if secret else "."),
            recommendation="Add these to the project's .gitignore file.",
            docs_url="https://git-scm.com/docs/gitignore",
            repair=RepairHint(kind="gitignore_add", params={"entries": missing}),
        )
        return
    yield c.finding(
        Status.PASSED,
        "Generated files are ignored by Git",
        "Git's ignore rules cover this project's generated and private files.",
        evidence=[("Ignored", listing(paths))],
    )
