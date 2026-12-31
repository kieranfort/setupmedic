"""Guarded access to files in the selected project."""

from __future__ import annotations

import fnmatch
import os
from pathlib import Path

import pathspec

MAX_FILE_BYTES = 8 * 1024 * 1024
SKIPPED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        "env",
        "dist",
        "build",
        "target",
        "out",
        ".next",
        ".nuxt",
        ".svelte-kit",
        ".tox",
        ".nox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".gradle",
        ".idea",
        "vendor",
        "bin",
        "obj",
        "coverage",
    }
)
ENV_TEMPLATE_SUFFIXES = (".example", ".sample", ".template", ".dist", ".defaults")


class UnsafeFile(Exception):
    """The file is outside the project, too large, or must never be read."""


def is_env_file(name: str) -> bool:
    """Files that may hold secrets. Only their existence is ever reported."""
    lower = name.lower()
    if lower.endswith(ENV_TEMPLATE_SUFFIXES):
        return False
    return lower == ".env" or fnmatch.fnmatch(lower, ".env.*") or lower == ".envrc"


class ProjectFiles:
    def __init__(self, root: Path) -> None:
        self.root = Path(os.path.realpath(root))

    def path(self, name: str) -> Path:
        return self.root / name

    def exists(self, name: str) -> bool:
        try:
            return self.path(name).is_file()
        except OSError:
            return False

    def read(self, name: str) -> str:
        """Read a text file, refusing secrets and links that leave the project."""
        path = self.path(name)
        real = Path(os.path.realpath(path))
        if is_env_file(path.name) or is_env_file(real.name):
            raise UnsafeFile("Environment files are never read")
        if not real.is_relative_to(self.root):
            raise UnsafeFile("The file is a link to somewhere outside the project")
        if real.stat().st_size > MAX_FILE_BYTES:
            raise UnsafeFile("The file is too large to inspect")
        return real.read_text(encoding="utf-8-sig")

    def gitignore(self) -> pathspec.GitIgnoreSpec | None:
        try:
            lines = self.read(".gitignore").splitlines()
            return pathspec.GitIgnoreSpec.from_lines(lines)
        except (OSError, UnsafeFile, ValueError):
            return None

    def nested_dirs(self, depth: int = 2, limit: int = 300) -> list[Path]:
        """Nearby folders that could hold a sub-project, skipping ignored ones."""
        ignore = self.gitignore()
        found: list[Path] = []
        level = [self.root]
        for _ in range(depth):
            following: list[Path] = []
            for directory in level:
                try:
                    with os.scandir(directory) as entries:
                        children = sorted(
                            e.name
                            for e in entries
                            if e.is_dir(follow_symlinks=False)
                            and e.name not in SKIPPED_DIRS
                            and not e.name.startswith(".")
                        )
                except OSError:
                    continue
                for name in children:
                    child = directory / name
                    relative = child.relative_to(self.root).as_posix() + "/"
                    if ignore and ignore.match_file(relative):
                        continue
                    following.append(child)
                    if len(found) + len(following) >= limit:
                        return found + following
            found += following
            level = following
        return found
