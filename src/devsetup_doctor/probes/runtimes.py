"""Finds every Python and Node.js installation a developer could be using."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from devsetup_doctor.core.environment import Environment
from devsetup_doctor.core.models import ToolInfo
from devsetup_doctor.core.process import CommandRunner
from devsetup_doctor.probes.tools import apple_tools_installed, is_placeholder

# Isolated mode (-I) keeps the current directory, user site-packages and
# PYTHON* variables out of the way, so only the interpreter itself is measured.
_PROBE = (
    "import sys,json,importlib.util as u;"
    "print(json.dumps({'version':'.'.join(map(str,sys.version_info[:3])),"
    "'prefix':sys.prefix,'base':sys.base_prefix,"
    "'pip':u.find_spec('pip') is not None,"
    "'venv':u.find_spec('venv') is not None and u.find_spec('ensurepip') is not None}))"
)


@dataclass(frozen=True)
class PythonRuntime:
    path: str
    version: str
    prefix: str
    default: bool = False
    has_pip: bool = False
    has_venv: bool = False
    is_venv: bool = False
    on_path: bool = True


@dataclass(frozen=True)
class NodeRuntime:
    path: str
    version: str
    default: bool = False
    manager: str | None = None


def _python_candidates(env: Environment, runner: CommandRunner) -> list[tuple[Path, bool]]:
    """(path, on_path), with the default interpreter first."""
    apple = apple_tools_installed(env, runner)
    names = ["python3", "python", *(f"python3.{minor}" for minor in range(20, 7, -1))]
    found: list[tuple[Path, bool]] = []
    for name in names:
        found += [(p, True) for p in env.which_all(name) if not is_placeholder(p, env, apple)]

    exe = "python.exe" if env.os == "windows" else "bin/python3"
    roots = [
        env.home / ".pyenv" / "versions",
        env.home / ".pyenv" / "pyenv-win" / "versions",
        env.home / ".local" / "share" / "uv" / "python",
        env.home / "AppData" / "Roaming" / "uv" / "python",
        env.home / "AppData" / "Local" / "Programs" / "Python",
    ]
    for root in roots:
        try:
            children = sorted(root.iterdir(), reverse=True)[:12]
        except OSError:
            continue
        found += [(c / exe, False) for c in children if (c / exe).is_file()]
    for directory in env.known_bin_dirs:
        match = env.find_in(directory, "python3")
        if match and "shims" not in match.parts:
            found.append((match, False))
    return found


def find_pythons(env: Environment, runner: CommandRunner) -> list[PythonRuntime]:
    unique: dict[str, tuple[Path, bool]] = {}
    for path, on_path in _python_candidates(env, runner):
        # A venv's python is a symlink to its base, so compare directories too.
        key = f"{os.path.realpath(path)}|{os.path.realpath(path.parent)}"
        unique.setdefault(key, (path, on_path))

    def probe(item: tuple[int, tuple[Path, bool]]) -> PythonRuntime | None:
        index, (path, on_path) = item
        result = runner.run([path, "-I", "-c", _PROBE])
        try:
            data = json.loads(result.stdout) if result.ok else None
            if not data:
                return None
            return PythonRuntime(
                path=str(path),
                version=data["version"],
                prefix=data["prefix"],
                default=index == 0 and on_path,
                has_pip=data["pip"],
                has_venv=data["venv"],
                is_venv=data["prefix"] != data["base"],
                on_path=on_path,
            )
        except (ValueError, KeyError, TypeError):
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        runtimes = [r for r in pool.map(probe, enumerate(list(unique.values())[:24])) if r]
    seen: set[str] = set()
    result = []
    for runtime in runtimes:
        if runtime.prefix + runtime.version not in seen:
            seen.add(runtime.prefix + runtime.version)
            result.append(runtime)
    return result


def preferred_node(nodes: Iterable[NodeRuntime]) -> NodeRuntime | None:
    """The easiest version to switch to: version managers first, then the newest."""

    def rank(node: NodeRuntime) -> tuple[bool, tuple[int, ...]]:
        managed = node.manager is not None or ".nvm" in node.path
        return managed, tuple(int(p) for p in re.findall(r"\d+", node.version)[:3])

    return max(nodes, key=rank, default=None)


_NODE_DIR = re.compile(r"^v?(\d+\.\d+\.\d+)$")


def find_nodes(env: Environment, node: ToolInfo) -> list[NodeRuntime]:
    """Node versions on PATH plus those installed by common version managers.

    Version managers name each folder after its version, so nothing is executed.
    """
    found = [
        NodeRuntime(location.path, location.version, location.selected)
        for location in node.locations
        if location.version
    ]
    roots = {
        "nvm": env.home / ".nvm" / "versions" / "node",
        "fnm": env.home / ".local" / "share" / "fnm" / "node-versions",
        "Volta": env.home / ".volta" / "tools" / "image" / "node",
        "nvm-windows": env.home / "AppData" / "Roaming" / "nvm",
    }
    known = {n.version for n in found}
    for manager, root in roots.items():
        try:
            children = sorted(root.iterdir())
        except OSError:
            continue
        for child in children:
            match = _NODE_DIR.match(child.name)
            if match and match.group(1) not in known:
                known.add(match.group(1))
                found.append(NodeRuntime(str(child), match.group(1), manager=manager))
    return found
