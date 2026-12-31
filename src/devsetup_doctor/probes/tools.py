"""Detects developer tools with fixed, read-only version commands."""

from __future__ import annotations

import os
import plistlib
import re
from collections.abc import Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from devsetup_doctor.core.environment import Environment
from devsetup_doctor.core.models import ToolGroup, ToolInfo, ToolLocation, ToolState
from devsetup_doctor.core.process import CommandRunner

VERSION = r"(\d+\.\d+(?:\.\d+)*(?:[-+._]?[0-9A-Za-z]+)*)"
_MAX_LOCATIONS = 4


@dataclass(frozen=True)
class ToolSpec:
    id: str
    name: str
    group: ToolGroup
    commands: tuple[str, ...]
    homepage: str
    args: tuple[str, ...] = ("--version",)
    pattern: str = VERSION
    mac_apps: tuple[str, ...] = ()
    windows_apps: tuple[str, ...] = field(default=())


G = ToolGroup
TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        "python",
        "Python",
        G.LANGUAGES,
        ("python3", "python"),
        "https://www.python.org/downloads/",
        pattern=r"Python " + VERSION,
    ),
    ToolSpec("node", "Node.js", G.LANGUAGES, ("node",), "https://nodejs.org/en/download"),
    ToolSpec(
        "java",
        "Java",
        G.LANGUAGES,
        ("java",),
        "https://adoptium.net/",
        args=("-version",),
        pattern=r'version "?([0-9][0-9._+-]*)',
    ),
    ToolSpec(
        "go",
        "Go",
        G.LANGUAGES,
        ("go",),
        "https://go.dev/dl/",
        args=("version",),
        pattern=r"go(\d+\.\d+(?:\.\d+)?)",
    ),
    ToolSpec("rust", "Rust", G.LANGUAGES, ("rustc",), "https://rustup.rs/"),
    ToolSpec("dotnet", ".NET", G.LANGUAGES, ("dotnet",), "https://dotnet.microsoft.com/download"),
    ToolSpec(
        "pip",
        "pip",
        G.PYTHON_TOOLS,
        ("pip3", "pip"),
        "https://pip.pypa.io/",
        pattern=r"pip " + VERSION,
    ),
    ToolSpec("uv", "uv", G.PYTHON_TOOLS, ("uv",), "https://docs.astral.sh/uv/"),
    ToolSpec("poetry", "Poetry", G.PYTHON_TOOLS, ("poetry",), "https://python-poetry.org/"),
    ToolSpec("conda", "Conda", G.PYTHON_TOOLS, ("conda",), "https://docs.conda.io/"),
    ToolSpec("pipx", "pipx", G.PYTHON_TOOLS, ("pipx",), "https://pipx.pypa.io/"),
    ToolSpec("pdm", "PDM", G.PYTHON_TOOLS, ("pdm",), "https://pdm-project.org/"),
    ToolSpec("hatch", "Hatch", G.PYTHON_TOOLS, ("hatch",), "https://hatch.pypa.io/"),
    ToolSpec("npm", "npm", G.NODE_TOOLS, ("npm",), "https://docs.npmjs.com/"),
    ToolSpec("pnpm", "pnpm", G.NODE_TOOLS, ("pnpm",), "https://pnpm.io/"),
    ToolSpec("yarn", "Yarn", G.NODE_TOOLS, ("yarn",), "https://yarnpkg.com/"),
    ToolSpec("bun", "Bun", G.NODE_TOOLS, ("bun",), "https://bun.sh/"),
    ToolSpec("git", "Git", G.DEVELOPER_TOOLS, ("git",), "https://git-scm.com/downloads"),
    ToolSpec(
        "docker",
        "Docker",
        G.DEVELOPER_TOOLS,
        ("docker",),
        "https://docs.docker.com/get-started/get-docker/",
        mac_apps=("Docker.app",),
        windows_apps=("Docker/Docker/resources/bin/docker.exe",),
    ),
    ToolSpec(
        "vscode",
        "VS Code",
        G.EDITORS,
        ("code",),
        "https://code.visualstudio.com/",
        mac_apps=("Visual Studio Code.app",),
        windows_apps=("Microsoft VS Code/Code.exe",),
    ),
    ToolSpec(
        "cursor",
        "Cursor",
        G.EDITORS,
        ("cursor",),
        "https://cursor.com/",
        mac_apps=("Cursor.app",),
        windows_apps=("cursor/Cursor.exe",),
    ),
    ToolSpec(
        "zed",
        "Zed",
        G.EDITORS,
        ("zed", "zeditor"),
        "https://zed.dev/",
        mac_apps=("Zed.app",),
        windows_apps=("Zed/Zed.exe",),
    ),
)
SPECS = {spec.id: spec for spec in TOOLS}

_APPLE_STUBS = frozenset({"/usr/bin/git", "/usr/bin/python3", "/usr/bin/pip3"})


def apple_tools_installed(env: Environment, runner: CommandRunner) -> bool:
    if env.os != "macos":
        return True
    return runner.run(["/usr/bin/xcode-select", "-p"], timeout=3).ok


def is_placeholder(path: Path, env: Environment, apple_tools: bool) -> bool:
    """True for OS-provided stand-ins that open an installer when run."""
    if env.os == "macos":
        return not apple_tools and str(path) in _APPLE_STUBS
    if env.os == "windows" and "windowsapps" in str(path).lower():
        try:
            return path.stat().st_size == 0
        except OSError:
            return True
    return False


def _app_version(app: Path) -> str | None:
    try:
        with (app / "Contents" / "Info.plist").open("rb") as handle:
            version = plistlib.load(handle).get("CFBundleShortVersionString")
        return str(version) if version else None
    except (OSError, plistlib.InvalidFileException, ValueError):
        return None


def _read_version(
    spec: ToolSpec, path: Path, runner: CommandRunner
) -> tuple[str | None, str | None, str]:
    """Returns (version, problem, raw output)."""
    result = runner.run([path, *spec.args])
    if result.outcome == "timeout":
        return None, f"Did not respond within {runner.timeout:g} seconds.", result.text
    if result.outcome in ("not_found", "error"):
        return None, "The file exists but could not be started.", result.text
    match = re.search(spec.pattern, result.text)
    if match and result.ok:
        return match.group(1), None, result.text
    if spec.id == "java" and "Unable to locate a Java Runtime" in result.text:
        return (
            None,
            "macOS provides a placeholder command, but no Java runtime is installed.",
            result.text,
        )
    return None, f"The version command failed (exit code {result.returncode}).", result.text


def _probe(spec: ToolSpec, env: Environment, runner: CommandRunner, apple_tools: bool) -> ToolInfo:
    info = ToolInfo(
        id=spec.id,
        name=spec.name,
        group=spec.group,
        state=ToolState.NOT_FOUND,
        homepage=spec.homepage,
    )
    placeholder = False
    paths: list[Path] = []
    for command in spec.commands:
        for path in env.which_all(command):
            if is_placeholder(path, env, apple_tools):
                placeholder = True
            elif os.path.realpath(path) not in {os.path.realpath(p) for p in paths}:
                paths.append(path)
        if paths:
            break  # Prefer the first spelling; `python` may be a different install.

    problem: str | None = None
    for index, path in enumerate(paths[:_MAX_LOCATIONS]):
        version, error, output = _read_version(spec, path, runner)
        info.locations.append(ToolLocation(path=str(path), version=version, selected=index == 0))
        if index == 0:
            info.version, info.version_output, problem = version, output, error
    if paths:
        info.path = str(paths[0])
        info.state = ToolState.BROKEN if problem else ToolState.INSTALLED
        info.note = problem
        if spec.id == "java" and problem and "placeholder" in problem:
            info.state, info.path, info.locations = ToolState.NOT_FOUND, None, []
        return info

    for directory in env.known_bin_dirs:
        for command in spec.commands:
            match = env.find_in(directory, command)
            if match and not is_placeholder(match, env, apple_tools):
                version, problem, _ = _read_version(spec, match, runner)
                info.locations = [ToolLocation(path=str(match), version=version)]
                info.version, info.state = version, ToolState.NOT_ON_PATH
                info.note = "Installed, but its folder is not on PATH."
                return info

    apps = spec.mac_apps if env.os == "macos" else spec.windows_apps
    for app_dir in env.app_dirs:
        for name in apps:
            app = app_dir / name
            if app.exists():
                info.version = _app_version(app) if env.os == "macos" else None
                info.state = ToolState.NOT_ON_PATH
                info.locations = [ToolLocation(path=str(app), version=info.version)]
                info.note = f"The app is installed, but the `{spec.commands[0]}` command is not."
                return info

    if placeholder:
        info.note = "Only an operating system placeholder was found, not the tool itself."
    return info


class ToolSet(Mapping[str, ToolInfo]):
    """Tools by id. Each is probed on first use, so scans only pay for what they need."""

    def __init__(self, env: Environment, runner: CommandRunner) -> None:
        self._env = env
        self._runner = runner
        self._found: dict[str, ToolInfo] = {}

    @cached_property
    def _apple_tools(self) -> bool:
        return apple_tools_installed(self._env, self._runner)

    def __getitem__(self, tool_id: str) -> ToolInfo:
        if tool_id not in self._found:
            spec = SPECS[tool_id]
            self._found[tool_id] = _probe(spec, self._env, self._runner, self._apple_tools)
        return self._found[tool_id]

    def __iter__(self) -> Iterator[str]:
        return iter(SPECS)

    def __len__(self) -> int:
        return len(SPECS)

    def probe_all(self) -> list[ToolInfo]:
        _ = self._apple_tools  # Settled first, so the workers don't repeat it.
        with ThreadPoolExecutor(max_workers=8) as pool:
            return list(pool.map(self.__getitem__, SPECS))
