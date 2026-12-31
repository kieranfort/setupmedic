"""Runs the real app on a pretend computer, for the browser tests.

    python -m tests.browser_server ROOT [--tools none] [--delay 0.05]

Everything it reads and changes is inside ROOT. Starting it again with the
same ROOT is the same as closing and reopening the app.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from setupmedic.api import server
from setupmedic.api.routes import app_state, projects
from setupmedic.core.engine import DiagnosticEngine
from setupmedic.service import MedicService
from tests.support import Machine, install_node_package, make_venv


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def build_projects(root: Path) -> None:
    current = f"{sys.version_info.major}.{sys.version_info.minor}"

    shop = root / "shop"
    write(
        shop / "pyproject.toml",
        '[project]\nname = "shop"\nversion = "1.0"\nrequires-python = ">=3.11"\n'
        'dependencies = ["flask>=3", "requests"]\n',
    )
    write(
        shop / "package.json",
        json.dumps(
            {
                "name": "shop-frontend",
                "engines": {"node": ">=22"},
                "dependencies": {"react": "^19.0.0", "vite": "^7.0.0"},
            }
        ),
    )
    write(shop / "app.py", "import flask\n")
    write(shop / ".env", "SECRET_KEY=never-show-this\n")
    write(shop / ".gitignore", "dist/\n")

    healthy = root / "healthy-python"
    write(healthy / "requirements.txt", "flask==3.1.0\n")
    write(healthy / ".gitignore", ".venv/\n__pycache__/\n.env\n")
    make_venv(healthy, f"{current}.0", {"flask": ("3.1.0", [])})

    write(root / "wrong-python" / "pyproject.toml", '[project]\nname="x"\nrequires-python="<3.9"\n')
    write(root / "broken-config" / "pyproject.toml", '[project\nname = "broken\n')

    node = root / "healthy node"
    write(node / "package.json", json.dumps({"name": "site", "dependencies": {"react": "^19.0.0"}}))
    write(
        node / "package-lock.json",
        json.dumps(
            {
                "name": "site",
                "lockfileVersion": 3,
                "packages": {
                    "": {"name": "site", "dependencies": {"react": "^19.0.0"}},
                    "node_modules/react": {"version": "19.1.0"},
                },
            }
        ),
    )
    write(node / ".gitignore", "node_modules/\n.env\n")
    install_node_package(node, "react", "19.1.0")

    (root / "empty").mkdir()
    write(root / "photos" / "holiday.txt", "Nothing to do with code.\n")
    write(root / "large" / "package.json", '{"name": "' + "x" * 9_000_000 + '"}')
    write(root / "long-name" / "package.json", '{"name": "' + "x" * 6_000_000 + '"}')
    for project in (shop, healthy, node):
        subprocess.run(["git", "init", "-q", str(project)], check=True)


def build_machine(root: Path, tools: str) -> Machine:
    machine = Machine(root / "computer", exist_ok=True)
    if tools == "none":
        return machine
    version = ".".join(str(n) for n in sys.version_info[:3])
    python = machine.add_python(version)
    # Creating a virtual environment really runs this one.
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    old = root / "computer" / "old"
    machine.add_python("3.8.10", directory=old)
    machine.add_node("20.19.0")
    machine.add_git()
    machine.add("uv", "uv 0.9.0")
    machine.add("docker", "Docker version 28.0.1, build 068a01e")
    machine.add("code", "1.105.0")
    machine.set_path(machine.bin, old, root / "computer" / "removed")
    return machine


class PretendService(MedicService):
    def __init__(self, machine: Machine, directory: Path, delay: float) -> None:
        self.machine, self.delay = machine, delay
        super().__init__(directory, machine.env)

    def engine(self) -> DiagnosticEngine:
        engine = DiagnosticEngine(self.settings, self.machine.env, self.machine.runner)
        if self.delay:
            run = engine.run

            def slowly(project, progress=None):  # type: ignore[no-untyped-def]
                def report(message: str, completed: int, total: int) -> None:
                    time.sleep(self.delay)
                    if progress:
                        progress(message, completed, total)

                return run(project, report)

            engine.run = slowly  # type: ignore[method-assign]
        return engine


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--tools", choices=("normal", "none"), default="normal")
    parser.add_argument("--delay", type=float, default=0)
    options = parser.parse_args()
    root = options.root.resolve()
    if not (root / "code").exists():
        (root / "code").mkdir(parents=True)
        build_projects(root / "code")
    data = root / "data"
    data.mkdir(exist_ok=True)

    # The native folder window can't be automated, so a file holds its answer.
    def pick(*_: object) -> tuple[bool, str | None]:
        answer = root / "picked"
        text = answer.read_text() if answer.exists() else ""
        return text != "unavailable", text if text not in ("", "unavailable") else None

    projects.pick_folder = pick  # type: ignore[assignment]
    app_state.is_elevated = lambda: False
    sys.modules["setupmedic.service"].is_elevated = lambda: False  # type: ignore[attr-defined]
    service = PretendService(build_machine(root, options.tools), data, options.delay)
    server.serve(service, open_browser=False, on_ready=lambda url: print(url, flush=True))


if __name__ == "__main__":
    main()
