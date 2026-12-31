"""Turns findings into repair plans.

A plan is automatic only when it consists of the actions in ``fixes/actions``,
which are limited to creating an environment and editing one small file.
Everything else is a set of instructions for the user to follow.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from packaging.version import Version

from devsetup_doctor.core.context import ScanContext
from devsetup_doctor.core.models import Finding, RepairPlan, RepairStep, Scan, ScanKind
from devsetup_doctor.diagnostics.lifecycle import NODE_EOL, PYTHON_EOL, python_eol
from devsetup_doctor.fixes.actions.base import Action
from devsetup_doctor.fixes.actions.create_venv import CreateVenv
from devsetup_doctor.fixes.actions.edit_file import EditFile
from devsetup_doctor.fixes.guidance import (
    activate_command,
    add_to_path,
    install_python,
    node_steps,
    profile_file,
    quote,
)
from devsetup_doctor.probes.runtimes import PythonRuntime
from devsetup_doctor.project import semver
from devsetup_doctor.project.detector import python_satisfies
from devsetup_doctor.project.facts import describe_spec

_RESCAN = "Scan again. The finding should be marked as passed."


@dataclass
class Draft:
    title: str
    explanation: str
    consequences: str
    steps: list[RepairStep] = field(default_factory=list)
    actions: list[Action] = field(default_factory=list)
    affected: list[str] = field(default_factory=list)
    reversible: bool = True
    reversibility: str = "Each step can be undone by hand."
    verification: str = _RESCAN
    key: str | None = None  # Findings that share a key share one plan.


@dataclass
class PreparedPlan:
    """A plan as shown to the user, with the actions that would carry it out."""

    plan: RepairPlan
    actions: list[Action]


Builder = Callable[[Finding, dict[str, Any], ScanContext], Draft | None]
_BUILDERS: dict[str, Builder] = {}


def _builder(kind: str) -> Callable[[Builder], Builder]:
    def decorate(fn: Builder) -> Builder:
        _BUILDERS[kind] = fn
        return fn

    return decorate


def _minor(version: str) -> str:
    return ".".join(version.split(".")[:2])


def recommended_python(spec: str) -> str:
    """The newest supported minor version that fits, for install instructions."""
    today = date.today()
    options = sorted(
        (v for v, end in PYTHON_EOL.items() if end >= today), key=Version, reverse=True
    )
    # The newest release often lacks prebuilt packages, so prefer the one before.
    for version in [*options[1:], *options[:1]]:
        if not spec or python_satisfies(f"{version}.99", spec):
            return version
    named = re.search(r"(\d+\.\d+)", spec)
    return named[1] if named else options[0]


def _choose_python(ctx: ScanContext, spec: str) -> PythonRuntime | None:
    usable = [
        p
        for p in ctx.pythons
        if p.has_venv and not p.is_venv and (not spec or python_satisfies(p.version, spec))
    ]
    today = date.today()
    supported = [p for p in usable if (python_eol(p.version) or today) >= today]
    pool = supported or usable
    default = next((p for p in pool if p.default), None)
    return default or max(pool, key=lambda p: Version(p.version), default=None)


def _install_commands(ctx: ScanContext, venv: str) -> list[RepairStep]:
    facts = ctx.facts
    py = facts.python
    assert py is not None  # noqa: S101 - only used for Python findings
    managed = {
        "uv": "uv sync",
        "Poetry": "poetry install",
        "PDM": "pdm install",
        "Pipenv": "pipenv install --dev",
        "Conda": "conda env update --file environment.yml",
    }
    if py.manager in managed:
        return [
            RepairStep(
                title=f"Install with {py.manager}",
                detail=f"This project uses {py.manager} ({py.manager_evidence}).",
                command=managed[py.manager],
            )
        ]
    steps = [RepairStep(title="Activate the environment", command=activate_command(ctx.env, venv))]
    names = [f.name for f in facts.config_files if f.name.startswith("requirements")]
    if "requirements.txt" in names:
        steps.append(
            RepairStep(
                title="Install the required packages",
                detail="This downloads packages from PyPI, or the index your pip is set to use.",
                command="python -m pip install -r requirements.txt",
            )
        )
    elif py.is_package:
        steps.append(
            RepairStep(
                title="Install the project and its packages",
                detail="This runs the project's own build configuration, so only do it for code you trust.",
                command="python -m pip install -e .",
            )
        )
    for name in names:
        if name != "requirements.txt":
            steps.append(
                RepairStep(
                    title=f"Install the packages in {name}",
                    detail="Usually only needed for development or testing.",
                    command=f"python -m pip install -r {quote(ctx.env, name)}",
                )
            )
    if len(steps) == 1:
        quoted = " ".join(quote(ctx.env, f"{d.name}{d.spec}") for d in py.dependencies[:12])
        steps.append(
            RepairStep(title="Install the packages", command=f"python -m pip install {quoted}")
        )
    return steps


@_builder("create_venv")
def _create_venv(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    spec = params.get("requirement", "")
    python = _choose_python(ctx, spec)
    if python is None:
        return _install_python(finding, params, ctx)
    target = ctx.facts.root / ".venv"
    if target.exists():
        return Draft(
            title="Replace the .venv folder",
            explanation="Something named .venv is already there, but it isn't a virtual environment.",
            consequences="The existing item is kept under a new name.",
            steps=[
                RepairStep(title="Look at what's there", command="ls -la .venv"),
                RepairStep(title="Rename it", command="mv .venv .venv-old"),
                RepairStep(title="Scan again", detail="You can then create the environment here."),
            ],
        )
    return Draft(
        title="Create a virtual environment",
        explanation=(
            f"Creates a .venv folder in the project using Python {python.version}. It starts out "
            "with only pip in it. Installing the project's packages is a separate step."
        ),
        consequences="Adds one new folder. No existing files change, and nothing is downloaded.",
        actions=[CreateVenv(python.path, python.version, target)],
        affected=[str(target)],
        reversibility="Delete the .venv folder to go back. DevSetup Doctor never deletes it for you.",
        verification="Checks that the environment has a working Python that meets the project's requirement.",
        key="create_venv",
    )


@_builder("recreate_venv")
def _recreate_venv(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    spec, venv = params.get("requirement", ""), params["venv"]
    python = _choose_python(ctx, spec)
    steps: list[RepairStep] = []
    if python is None:
        steps += install_python(ctx.env, recommended_python(spec))[:-1]
    windows = ctx.env.os == "windows"
    command = quote(ctx.env, python.path) if python else f"python{recommended_python(spec)}"
    steps += [
        RepairStep(
            title="Set the old environment aside",
            detail="Renaming it keeps it available until the new one works.",
            command=f"{'Rename-Item' if windows else 'mv'} {venv} {venv}-old",
        ),
        RepairStep(title="Create a new environment", command=f"{command} -m venv {venv}"),
        *_install_commands(ctx, venv),
        RepairStep(
            title=f"Delete {venv}-old when everything works",
            detail="It only contains installed packages, not your code.",
        ),
    ]
    return Draft(
        title=f"Rebuild {venv}",
        explanation="A virtual environment can't be repaired in place, but it's quick to rebuild.",
        consequences="Packages you installed by hand and didn't record will need installing again.",
        steps=steps,
        affected=[str(ctx.facts.root / venv)],
        reversibility=f"Rename {venv}-old back to {venv}.",
        key="recreate_venv",
    )


@_builder("install_python_deps")
def _install_python_deps(
    finding: Finding, params: dict[str, Any], ctx: ScanContext
) -> Draft | None:
    return Draft(
        title="Install the Python packages",
        explanation=(
            "Installing packages downloads code and can run it, so DevSetup Doctor gives you the "
            "command instead of running it."
        ),
        consequences="Downloads packages into the virtual environment. Versions already there may change.",
        steps=_install_commands(ctx, params["venv"]),
        affected=[str(ctx.facts.root / params["venv"])],
        reversibility="Rebuild the virtual environment to go back.",
        key="install_python_deps",
    )


@_builder("install_python")
def _install_python(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    spec = params.get("requirement", "")
    version = recommended_python(spec)
    return Draft(
        title=f"Install Python {version}",
        explanation=f"Python {version} is supported"
        + (f" and meets the project's requirement ({describe_spec(spec)})." if spec else "."),
        consequences="Adds another Python. Your current one stays as it is.",
        steps=install_python(ctx.env, version),
        reversibility="Uninstall it the same way you installed it.",
        key="install_python",
    )


@_builder("switch_python")
def _switch_python(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    if ctx.project and ctx.project.python and not ctx.project.python.venvs:
        return _create_venv(finding, params, ctx)
    path = params["path"]
    return Draft(
        title="Use the newer Python for your projects",
        explanation=(
            "The safest way to change versions is one project at a time. Replacing the system's "
            "Python can break other programs."
        ),
        consequences="Only the project you do this in is affected.",
        steps=[
            RepairStep(
                title="Create a virtual environment with it",
                detail="Run this inside a project folder.",
                command=f"{quote(ctx.env, path)} -m venv .venv",
            ),
            RepairStep(title="Activate it", command=activate_command(ctx.env)),
            RepairStep(title="Confirm the version", command="python --version"),
        ],
        reversibility="Delete the project's .venv folder.",
        verification="`python --version` shows the new version while the environment is active.",
    )


@_builder("environment_selection")
def _environment_selection(
    finding: Finding, params: dict[str, Any], ctx: ScanContext
) -> Draft | None:
    venv = params.get("venv", ".venv")
    return Draft(
        title="Choose the right Python environment",
        explanation=(
            "Activating an environment puts its Python first on PATH for one terminal. "
            "`python -m pip` then always installs into that same Python."
        ),
        consequences="Only affects the terminal you run these in.",
        steps=[
            RepairStep(
                title="Leave the current environment",
                detail="Skip this if none is active.",
                command="deactivate",
            ),
            RepairStep(
                title="Activate the project's environment", command=activate_command(ctx.env, venv)
            ),
            RepairStep(
                title="Check which Python is running",
                command='python -c "import sys; print(sys.executable)"',
            ),
            RepairStep(
                title="In your editor, select the same interpreter",
                detail="In VS Code and Cursor, open the Command Palette and run “Python: Select Interpreter”.",
            ),
        ],
        reversibility="Close the terminal.",
        verification="The path printed in step 3 is inside the project's environment.",
        key="environment_selection",
    )


@_builder("resolve_python_conflict")
def _resolve_python_conflict(
    finding: Finding, params: dict[str, Any], ctx: ScanContext
) -> Draft | None:
    steps = [
        RepairStep(
            title="Find who needs what",
            detail="The evidence lists each package and the version it needs. Look for one that is pinned too tightly.",
        ),
        RepairStep(
            title="Loosen or align the versions",
            detail="Edit the project's requirements so every range overlaps. Change one package at a time.",
        ),
    ]
    if params.get("venv"):
        steps += _install_commands(ctx, params["venv"])
        steps.append(RepairStep(title="Check the result", command="python -m pip check"))
    return Draft(
        title="Resolve the package version conflict",
        explanation=(
            "Two requirements can't both be met. Which one should change depends on what your code "
            "needs, so this can't be decided automatically."
        ),
        consequences="Some package versions will change. Run your tests afterwards.",
        steps=steps,
        affected=sorted({d.source for d in ctx.facts.python.dependencies})
        if ctx.facts.python
        else [],
        reversibility="Undo your edits to the requirements and install again.",
    )


@_builder("resolve_node_conflict")
def _resolve_node_conflict(
    finding: Finding, params: dict[str, Any], ctx: ScanContext
) -> Draft | None:
    name = finding.evidence[0].label if finding.evidence else ""
    return Draft(
        title="Resolve the peer dependency conflict",
        explanation="Two packages expect different versions of something they share.",
        consequences="Package versions will change. Run your tests afterwards.",
        steps=[
            RepairStep(title="See why the versions were chosen", command=f"npm explain {name}"),
            RepairStep(
                title="Look for a release that accepts your version",
                command=f"npm view {name} peerDependencies",
            ),
            RepairStep(
                title="Update one side in package.json, then install",
                detail="Avoid --force and --legacy-peer-deps. They hide the conflict and leave you with untested versions.",
                command="npm install",
            ),
        ],
        affected=["package.json", "package-lock.json", "node_modules"],
        reversibility="Restore package.json and the lockfile from Git, then install again.",
    )


@_builder("install_node")
def _install_node(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    spec = params.get("requirement", "")
    today = date.today()
    # Even-numbered releases become long-term support releases.
    lts = [
        m
        for m, end in sorted(NODE_EOL.items(), key=lambda i: int(i[0]), reverse=True)
        if end >= today and int(m) % 2 == 0 and (not spec or semver.satisfies(f"{m}.99.0", spec))
    ]
    named = re.search(r"\d+", spec)
    version = (lts[0] if lts else named[0] if named else "") if spec else ""
    label = f"Node.js {version}" if version else "the current Node.js LTS release"
    return Draft(
        title=f"Install {label}",
        explanation=f"The requirement is {spec}."
        if spec
        else "LTS releases get fixes for the longest.",
        consequences="Packages with compiled parts may need reinstalling after you switch.",
        steps=node_steps(ctx.env, version, installed=False),
        reversibility="Switch back to the previous version with your version manager.",
        key="install_node",
    )


@_builder("switch_node")
def _switch_node(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    version = params["version"]
    return Draft(
        title=f"Switch to Node.js {version}",
        explanation="This version is already installed, so there's nothing to download.",
        consequences="Packages with compiled parts may need reinstalling after you switch.",
        steps=node_steps(
            ctx.env, version.split(".")[0], installed=True, path=params.get("path", "")
        ),
        reversibility="Switch back to the previous version the same way.",
        verification="Run `node --version`, restart DevSetup Doctor from that terminal, and scan again.",
        key="switch_node",
    )


@_builder("install_node_deps")
def _install_node_deps(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    node = ctx.facts.node
    if node is None:
        return None
    locked = bool(node.lockfiles)
    command = {
        "npm": "npm ci" if locked and node.has_node_modules is False else "npm install",
        "Yarn": "yarn install",
        "pnpm": "pnpm install",
        "Bun": "bun install",
    }.get(node.manager, "npm install")
    return Draft(
        title=f"Install the Node packages with {node.manager}",
        explanation=(
            "Installing packages downloads code, and packages can run scripts while they install. "
            "DevSetup Doctor gives you the command instead of running it."
        ),
        consequences="Creates or updates node_modules"
        + ("." if command == "npm ci" else ", and may update the lockfile."),
        steps=[
            RepairStep(
                title="Install the packages",
                detail=f"Run this in the project folder. {node.manager} was chosen because of: {node.manager_evidence}.",
                command=command,
            )
        ],
        affected=[str(ctx.facts.root / "node_modules")],
        reversibility="Restore the lockfile from Git. node_modules can be deleted and reinstalled at any time.",
        key="install_node_deps",
    )


@_builder("choose_lockfile")
def _choose_lockfile(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    return Draft(
        title="Keep one lockfile",
        explanation="Only your team can say which tool is the right one, so nothing is removed for you.",
        consequences="Removing a lockfile changes what the matching tool would install.",
        steps=[
            RepairStep(
                title="Find out which tool the project uses",
                detail="Look in the README and the CI configuration.",
            ),
            RepairStep(
                title="Check which lockfile changed most recently",
                command=f"git log -1 --format=%cr -- {' '.join(params['files'])}",
            ),
            RepairStep(title="Delete the other lockfiles and commit the change"),
        ],
        affected=list(params["files"]),
        reversibility="Restore a deleted lockfile from Git.",
    )


@_builder("sync_lockfile")
def _sync_lockfile(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    name = params["file"]
    command = {"uv.lock": "uv lock", "poetry.lock": "poetry lock", "pdm.lock": "pdm lock"}.get(
        name, "npm install --package-lock-only --ignore-scripts"
    )
    return Draft(
        title=f"Update {name}",
        explanation="This works out versions for the packages you've added and records them.",
        consequences=f"Changes {name}. It needs a network connection.",
        steps=[
            RepairStep(title="Update the lockfile", command=command),
            RepairStep(title="Review what changed", command=f"git diff --stat -- {name}"),
        ],
        affected=[name],
        reversibility=f"Restore {name} from Git.",
    )


@_builder("pin_version_file")
def _pin_version_file(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    name, version = params["file"], params["version"]
    before = ctx.facts.files.read(name)
    return Draft(
        title=f"Change {name} to {version}",
        explanation=(
            f"{params['language']} {version} is installed and meets the requirement in the project's "
            f"main configuration ({describe_spec(params['requirement'])}). Only do this if that file is the correct one."
        ),
        consequences=f"Version managers will select {params['language']} {version} in this project.",
        actions=[
            EditFile(ctx.facts.root, name, before, f"{version}\n", f"Set the version in {name}")
        ],
        affected=[str(ctx.facts.root / name)],
        reversibility="A backup is saved first. You can undo this from History.",
        verification="Checks that every version file now agrees.",
    )


@_builder("version_conflict")
def _version_conflict(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    return Draft(
        title=f"Agree on one {params['language']} version",
        explanation="The files contradict each other, and only your team knows which is right.",
        consequences="Changes which version tools select for this project.",
        steps=[
            RepairStep(
                title="Decide which version the project should use",
                detail="Check what the CI configuration and deployment environment use.",
            ),
            RepairStep(
                title="Edit the files listed in the evidence so they match",
                detail=", ".join(e.label for e in finding.evidence),
            ),
        ],
        affected=[e.label for e in finding.evidence],
        reversibility="Undo your edits.",
    )


@_builder("gitignore_add")
def _gitignore_add(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    files = ctx.facts.files
    before = files.read(".gitignore") if files.exists(".gitignore") else None
    base = before or ""
    if base and not base.endswith("\n"):
        base += "\n"
    heading = "# Generated and private files\n"
    after = base + ("\n" if base else "") + heading + "".join(f"{e}\n" for e in params["entries"])
    return Draft(
        title="Add entries to .gitignore" if before is not None else "Create a .gitignore file",
        explanation="Tells Git to leave these paths out of future commits.",
        consequences="Files Git already tracks stay tracked. Nothing is deleted.",
        actions=[
            EditFile(
                ctx.facts.root,
                ".gitignore",
                before,
                after,
                f"Ignore {', '.join(params['entries'])}",
            )
        ],
        affected=[str(ctx.facts.root / ".gitignore")],
        reversibility="A backup is saved first. You can undo this from History."
        if before is not None
        else "Delete the new .gitignore file.",
        verification="Asks Git whether each path is now ignored.",
    )


@_builder("untrack_env")
def _untrack_env(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    files = " ".join(quote(ctx.env, f) for f in params["files"])
    return Draft(
        title="Stop tracking environment files",
        explanation=(
            "This removes the files from future commits but leaves them on your disk. They stay in "
            "the repository's history, so any secrets in them must be treated as exposed."
        ),
        consequences="Other people's copies of these files are deleted when they pull the change.",
        steps=[
            RepairStep(title="Stop tracking the files", command=f"git rm --cached -- {files}"),
            RepairStep(title="Ignore them from now on", detail="Add .env to .gitignore."),
            RepairStep(
                title="Commit the change", command='git commit -m "Stop tracking environment files"'
            ),
            RepairStep(
                title="Replace every secret they contained",
                detail="Create new keys and passwords with each provider, then revoke the old ones.",
            ),
        ],
        affected=list(params["files"]),
        reversibility="Before committing, run `git reset` to undo it.",
    )


@_builder("create_env_file")
def _create_env_file(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    template = params["template"]
    copy = "Copy-Item" if ctx.env.os == "windows" else "cp -n"
    return Draft(
        title="Create a .env file from the template",
        explanation="DevSetup Doctor never reads or writes .env files, so this one is for you to do.",
        consequences="Adds a new file that only you should have.",
        steps=[
            RepairStep(title="Copy the template", command=f"{copy} {template} .env"),
            RepairStep(title="Open .env and fill in your own values"),
            RepairStep(title="Make sure Git ignores it", command="git check-ignore .env"),
        ],
        affected=[".env"],
        reversibility="Delete the new .env file.",
    )


@_builder("fix_config")
def _fix_config(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    name = params["file"]
    return Draft(
        title=f"Correct {name}",
        explanation="Guessing what the file was meant to say could make things worse, so it's left to you.",
        consequences="Problems that this error was hiding may appear on the next scan.",
        steps=[
            RepairStep(title=f"Open {name}", detail=params.get("error") or ""),
            RepairStep(
                title="Look at that place and the line before it",
                detail="A missing or extra comma, quote or bracket is the most common cause.",
            ),
            RepairStep(
                title="If it used to work, see what changed",
                command=f"git diff HEAD -- {quote(ctx.env, name)}",
            ),
        ],
        affected=[str(ctx.facts.root / name)],
        reversibility="Restore the file from Git.",
    )


@_builder("path_add")
def _path_add(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    tool = ctx.tools[params["tool"]]
    if not tool.locations:
        return None
    separator = "\\" if ctx.env.os == "windows" else "/"
    directory = tool.locations[0].path.rsplit(separator, 1)[0]
    return Draft(
        title=f"Add {tool.name} to PATH",
        explanation="PATH is shared by everything you run, so DevSetup Doctor doesn't change it for you.",
        consequences=f"Other programs in {directory} become available too.",
        steps=add_to_path(ctx.env, directory),
        affected=[profile_file(ctx.env) if ctx.env.os != "windows" else "Your user PATH"],
        reversibility="Remove the line you added.",
        verification="Restart DevSetup Doctor from a new terminal and scan again.",
    )


@_builder("path_clean")
def _path_clean(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    windows = ctx.env.os == "windows"
    return Draft(
        title="Tidy up PATH",
        explanation="PATH is shared by everything you run, so DevSetup Doctor doesn't change it for you.",
        consequences="Commands stop working if you remove a folder that's still needed.",
        steps=[
            RepairStep(
                title="Find where the entries come from",
                detail="Search the Start menu for “Edit environment variables for your account”."
                if windows
                else "They're usually set in one of these files.",
                command=None
                if windows
                else "grep -n PATH ~/.zshrc ~/.zprofile ~/.bashrc ~/.bash_profile ~/.profile 2>/dev/null",
            ),
            RepairStep(title="Correct or remove the entries listed in the evidence"),
            RepairStep(title="Open a new terminal", detail="Open terminals keep the old PATH."),
        ],
        affected=["Your user PATH" if windows else "Shell startup files"],
        reversibility="Keep a copy of the file before you edit it.",
        verification="Restart DevSetup Doctor from a new terminal and scan again.",
        key="path_clean",
    )


@_builder("path_order")
def _path_order(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    tool = ctx.tools[params["tool"]]
    command = (tool.path or tool.id).replace("\\", "/").rsplit("/", 1)[-1]
    listing = f"where.exe {command}" if ctx.env.os == "windows" else f"which -a {command}"
    return Draft(
        title=f"Choose which {tool.name} runs",
        explanation="The first match on PATH wins. You only need to act if the wrong one is first.",
        consequences="Changing the order affects every command in the folders you move.",
        steps=[
            RepairStep(title="See the order", command=listing),
            RepairStep(
                title="Move the folder you want to the front of PATH",
                detail="Edit PATH in your account's environment variables."
                if ctx.env.os == "windows"
                else f"In {profile_file(ctx.env)}, the last line that adds to the front of PATH wins.",
            ),
        ],
        reversibility="Undo your edit.",
        verification="Open a new terminal and run the command in step 1 again.",
    )


@_builder("editor_command")
def _editor_command(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    tool = ctx.tools[params["tool"]]
    details = {
        "vscode": "Open the Command Palette and run “Shell Command: Install 'code' command in PATH”.",
        "cursor": "Open the Command Palette and run “Shell Command: Install 'cursor' command”.",
        "zed": "In the Zed menu, choose “Install CLI”.",
        "docker": "Open Docker and finish its first-time setup, which adds the docker command.",
    }
    return Draft(
        title=f"Install the {tool.name} command",
        explanation="This is optional. The app itself works without it.",
        consequences="Adds a small launcher command.",
        steps=[RepairStep(title=f"Open {tool.name}", detail=details.get(tool.id, ""))],
        reversibility="Remove the command from the same menu, where available.",
    )


def _install_tool_steps(ctx: ScanContext, tool_id: str) -> list[RepairStep]:
    env = ctx.env
    tool = ctx.tools[tool_id]
    command: str | None = None
    if tool_id in ("pnpm", "yarn") and env.which("corepack"):
        command = f"corepack enable {tool_id}"
    elif env.os == "macos" and tool_id == "git":
        command = "xcode-select --install"
    elif env.os == "macos" and env.which("brew"):
        formula = {
            "rust": "rust",
            "java": "temurin",
            "dotnet": "dotnet",
            "docker": "docker-desktop",
        }
        cask = "--cask " if tool_id in ("java", "docker") else ""
        command = f"brew install {cask}{formula.get(tool_id, tool_id)}"
    elif env.os == "windows" and env.which("winget"):
        packages = {
            "git": "Git.Git",
            "docker": "Docker.DockerDesktop",
            "go": "GoLang.Go",
            "rust": "Rustlang.Rustup",
        }
        command = f"winget install {packages[tool_id]}" if tool_id in packages else None
    return [
        RepairStep(
            title=f"Install {tool.name}",
            detail=f"Official instructions: {tool.homepage}",
            command=command,
        ),
        RepairStep(title="Open a new terminal and scan again"),
    ]


@_builder("install_tool")
def _install_tool(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    tool = ctx.tools[params["tool"]]
    return Draft(
        title=f"Install {tool.name}",
        explanation="DevSetup Doctor never installs software for you.",
        consequences=f"Adds {tool.name} to this computer.",
        steps=_install_tool_steps(ctx, tool.id),
        reversibility="Uninstall it the same way you installed it.",
        key=f"install_tool:{tool.id}",
    )


@_builder("reinstall_tool")
def _reinstall_tool(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    tool = ctx.tools[params["tool"]]
    return Draft(
        title=f"Reinstall {tool.name}",
        explanation="Run it once yourself first. Its own error message may point to a simpler fix.",
        consequences="Its settings are normally kept.",
        steps=[
            RepairStep(
                title="See its error", command=f"{quote(ctx.env, tool.path or tool.id)} --version"
            ),
            *_install_tool_steps(ctx, tool.id),
        ],
        reversibility="Install the previous version again.",
    )


@_builder("start_docker")
def _start_docker(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    linux = ctx.env.os == "linux"
    return Draft(
        title="Start Docker",
        explanation="The Docker engine has to be running before containers can start.",
        consequences="Docker uses memory while it's running.",
        steps=[
            RepairStep(
                title="Start the Docker service",
                detail="This asks for your password." if linux else "Open the Docker Desktop app.",
                command="sudo systemctl start docker" if linux else None,
            ),
            RepairStep(title="Check that it answers", command="docker version"),
        ],
        reversibility="Stop Docker again.",
    )


@_builder("git_identity")
def _git_identity(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    return Draft(
        title="Set your Git name and email",
        explanation="These appear on every commit you make, and are public in public repositories.",
        consequences="Applies to all projects that don't set their own.",
        steps=[
            RepairStep(title="Set your name", command='git config --global user.name "Your Name"'),
            RepairStep(
                title="Set your email",
                detail="GitHub and GitLab can give you a private address to use here.",
                command='git config --global user.email "you@example.com"',
            ),
        ],
        affected=["~/.gitconfig"],
        reversibility="Run the same commands with `--unset`.",
    )


@_builder("upgrade_vulnerable")
def _upgrade_vulnerable(finding: Finding, params: dict[str, Any], ctx: ScanContext) -> Draft | None:
    return Draft(
        title="Update vulnerable packages",
        explanation="Upgrading everything at once often breaks a project, so work through them one by one.",
        consequences="New versions can change behaviour. Run your tests after each update.",
        steps=[
            RepairStep(
                title="Read each advisory",
                detail="Look up the IDs in the evidence at https://osv.dev to find the fixed version.",
            ),
            RepairStep(
                title="Update one package to its fixed version",
                detail=", ".join(params["packages"][:10]),
            ),
            RepairStep(title="Run your tests, then continue with the next one"),
        ],
        reversibility="Restore your dependency files from Git and install again.",
    )


# Repairs that others depend on come first.
_ORDER = [
    "untrack_env",
    "fix_config",
    "pin_version_file",
    "version_conflict",
    "install_python",
    "install_node",
    "switch_node",
    "create_venv",
    "recreate_venv",
    "install_tool",
    "choose_lockfile",
    "sync_lockfile",
    "install_python_deps",
    "install_node_deps",
]


def _fingerprint(actions: list[Action]) -> str:
    payload = json.dumps([[a.preview().model_dump(), a.state()] for a in actions], sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def plan_repairs(scan: Scan, context: ScanContext) -> list[PreparedPlan]:
    """Build one plan per distinct repair for the problems in a scan."""
    prepared: dict[str, PreparedPlan] = {}
    for finding in scan.findings:
        if not finding.is_problem or finding.repair is None:
            continue
        builder = _BUILDERS.get(finding.repair.kind)
        if builder is None:
            continue
        try:
            draft = builder(finding, finding.repair.params, context)
        except Exception:  # noqa: S112
            # The project changed since this scan, so the plan no longer applies.
            continue
        if draft is None:
            continue
        plan_id = draft.key or finding.id
        if plan_id in prepared:
            prepared[plan_id].plan.finding_ids.append(finding.id)
            continue
        automatic = bool(draft.actions) and scan.kind == ScanKind.PROJECT
        prepared[plan_id] = PreparedPlan(
            plan=RepairPlan(
                id=plan_id,
                kind=draft.key.split(":")[0] if draft.key else finding.repair.kind,
                title=draft.title,
                problem=finding.title,
                finding_ids=[finding.id],
                explanation=draft.explanation,
                automatic=automatic,
                actions=[a.preview() for a in draft.actions],
                steps=draft.steps,
                affected=draft.affected,
                consequences=draft.consequences,
                reversible=draft.reversible,
                reversibility=draft.reversibility,
                verification=draft.verification,
                fingerprint=_fingerprint(draft.actions) if automatic else "",
            ),
            actions=draft.actions,
        )
    rank = {kind: i for i, kind in enumerate(_ORDER)}
    return sorted(prepared.values(), key=lambda p: rank.get(p.plan.kind, len(rank)))
