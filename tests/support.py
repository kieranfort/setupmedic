"""Builds controlled machines and projects for tests.

Scans run against a fake PATH and a fake process runner, so results never
depend on what is installed on the computer running the tests.
"""

from __future__ import annotations

import json
import shutil
import sys
from collections.abc import Callable
from pathlib import Path

from setupmedic.core.environment import Environment
from setupmedic.core.models import Finding, Scan
from setupmedic.core.process import CommandResult, CommandRunner

FIXTURES = Path(__file__).parent / "fixtures"
Reply = CommandResult | str | Callable[[tuple[str, ...]], CommandResult | str]


def result(stdout: str = "", *, code: int = 0, stderr: str = "") -> CommandResult:
    return CommandResult((), "ok" if code == 0 else "nonzero", code, stdout, stderr)


TIMEOUT = CommandResult((), "timeout")


def python_reply(version: str, *, pip: bool = True, venv: bool = True, prefix: str = "") -> str:
    where = prefix or f"/pythons/{version}"
    return json.dumps(
        {"version": version, "prefix": where, "base": where, "pip": pip, "venv": venv}
    )


class FakeRunner(CommandRunner):
    """Answers for programs by path or name; git is real unless replaced."""

    def __init__(self) -> None:
        super().__init__(timeout=8)
        self.replies: dict[str, Reply] = {}
        self.calls: list[tuple[str, ...]] = []
        self.real_git = shutil.which("git")

    def run(self, argv, *, timeout=None, cwd=None, max_output=1 << 20):  # type: ignore[no-untyped-def]
        args = tuple(str(a) for a in argv)
        self.calls.append(args)
        name = Path(args[0]).name.lower().removesuffix(".exe")
        reply = self.replies.get(args[0], self.replies.get(name))
        if name == "git" and cwd is not None and reply == "real":
            return super().run([self.real_git or "git", *args[1:]], cwd=cwd, timeout=20)
        if name == "git" and reply == "real":
            if args[1:] == ("--version",):
                return result("git version 2.50.0")
            return result("", code=1)
        if reply is None:
            return CommandResult(args, "not_found")
        if callable(reply):
            reply = reply(args)
        return result(reply) if isinstance(reply, str) else reply


class Machine:
    """A pretend computer. ``add`` puts an executable on its PATH."""

    def __init__(self, root: Path, *, exist_ok: bool = False) -> None:
        self.root = root
        self.home = root / "home"
        self.bin = root / "bin"
        self.home.mkdir(parents=True, exist_ok=exist_ok)
        self.bin.mkdir(exist_ok=exist_ok)
        self.runner = FakeRunner()
        self.env = Environment(
            os="windows" if sys.platform == "win32" else "linux",
            path=str(self.bin),
            home=self.home,
            shell="bash",
            bin_dirs=(),
            pathext=(".exe",) if sys.platform == "win32" else (),
        )

    def set_path(self, *entries: Path | str) -> None:
        self.env.path = self.env.path_separator.join(str(e) for e in entries)
        self.env.__dict__.pop("path_entries", None)

    def add(self, name: str, reply: Reply, directory: Path | None = None) -> Path:
        folder = directory or self.bin
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (f"{name}.exe" if sys.platform == "win32" else name)
        path.write_text(f"placeholder for {path}")
        path.chmod(0o755)
        self.runner.replies[str(path)] = reply
        return path

    def add_python(
        self, version: str, name: str = "python3", directory: Path | None = None
    ) -> Path:
        def reply(args: tuple[str, ...]) -> str:
            if "-c" in args:
                return python_reply(version)
            return f"Python {version}"

        return self.add(name, reply, directory)

    def add_node(self, version: str, npm: str | None = "10.9.0") -> None:
        self.add("node", f"v{version}")
        if npm:
            self.add("npm", npm)

    def add_git(self) -> None:
        self.add("git", "real")


def copy_fixture(name: str, target: Path) -> Path:
    shutil.copytree(FIXTURES / name, target)
    return target


def make_venv(
    project: Path,
    version: str = "3.12.4",
    packages: dict[str, tuple[str, list[str]]] | None = None,
    name: str = ".venv",
    *,
    python: bool = True,
) -> Path:
    """A virtual environment's files, without needing a real interpreter."""
    venv = project / name
    site = venv / "lib" / f"python{'.'.join(version.split('.')[:2])}" / "site-packages"
    site.mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text(f"home = /usr/bin\nversion = {version}\n")
    if python:
        (venv / "bin").mkdir()
        (venv / "bin" / "python").write_text("")
    for package, (release, requires) in (packages or {}).items():
        info = site / f"{package}-{release}.dist-info"
        info.mkdir()
        lines = [f"Name: {package}", f"Version: {release}"]
        lines += [f"Requires-Dist: {r}" for r in requires]
        (info / "METADATA").write_text("Metadata-Version: 2.1\n" + "\n".join(lines) + "\n\n")
    return venv


def install_node_package(project: Path, name: str, version: str, **manifest: object) -> None:
    folder = project / "node_modules" / name
    folder.mkdir(parents=True)
    (folder / "package.json").write_text(json.dumps({"name": name, "version": version, **manifest}))


def find(scan: Scan, finding_id: str) -> Finding:
    for item in scan.findings:
        if item.id == finding_id:
            return item
    raise AssertionError(f"{finding_id} not in {[f.id for f in scan.findings]}")


def evidence(item: Finding) -> dict[str, str]:
    return {e.label: e.value for e in item.evidence}
