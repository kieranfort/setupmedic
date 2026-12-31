"""A snapshot of the facts about this machine that diagnostics depend on.

Checks receive an ``Environment`` instead of reading ``os.environ`` so they can
be tested against any operating system or PATH.
"""

from __future__ import annotations

import os
import platform
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Literal

from devsetup_doctor.core.models import SystemInfo

OSName = Literal["macos", "windows", "linux", "other"]


def current_os() -> OSName:
    if sys.platform == "darwin":
        return "macos"
    if sys.platform == "win32":
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    return "other"


def _is_executable(path: Path, os_name: OSName) -> bool:
    try:
        if not path.is_file():
            return False
    except OSError:
        return False
    return os_name == "windows" or os.access(path, os.X_OK)


@dataclass
class Environment:
    os: OSName
    path: str
    home: Path
    shell: str | None = None
    virtual_env: str | None = None
    conda_prefix: str | None = None
    pathext: tuple[str, ...] = ()
    app_dirs: tuple[Path, ...] = field(default=())
    bin_dirs: tuple[Path, ...] | None = None  # Replaces known_bin_dirs when set.

    @classmethod
    def current(cls, environ: Mapping[str, str] | None = None) -> Environment:
        env = os.environ if environ is None else environ
        os_name = current_os()
        path = env.get("PATH", "")
        virtual_env = env.get("VIRTUAL_ENV") or None

        # `uv run devdoctor` puts our own environment first on PATH. That is an
        # artefact of how we were started, not part of the user's setup.
        if (
            "UV_RUN_RECURSION_DEPTH" in env
            and virtual_env
            and os.path.realpath(virtual_env) == os.path.realpath(sys.prefix)
        ):
            own = {os.path.realpath(os.path.join(virtual_env, d)) for d in ("bin", "Scripts")}
            path = os.pathsep.join(
                e for e in path.split(os.pathsep) if not e or os.path.realpath(e) not in own
            )
            virtual_env = None

        home = Path.home()
        app_dirs: list[Path] = []
        if os_name == "macos":
            app_dirs = [Path("/Applications"), home / "Applications"]
        elif os_name == "windows":
            for key, sub in (
                ("LOCALAPPDATA", "Programs"),
                ("PROGRAMFILES", ""),
                ("PROGRAMFILES(X86)", ""),
            ):
                if env.get(key):
                    app_dirs.append(Path(env[key]) / sub)
        shell = env.get("SHELL")
        if os_name == "windows":
            # COMSPEC is always cmd.exe, so only PowerShell leaves a usable trace.
            shell = "powershell" if env.get("PSMODULEPATH") else None
        return cls(
            os=os_name,
            path=path,
            home=home,
            shell=Path(shell).name if shell else None,
            virtual_env=virtual_env,
            conda_prefix=env.get("CONDA_PREFIX") or None,
            pathext=tuple(
                e.lower() for e in env.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if e
            )
            if os_name == "windows"
            else (),
            app_dirs=tuple(app_dirs),
        )

    @property
    def path_separator(self) -> str:
        return ";" if self.os == "windows" else ":"

    @cached_property
    def path_entries(self) -> list[str]:
        """PATH exactly as written, including empty and malformed entries."""
        return self.path.split(self.path_separator) if self.path else []

    def candidates(self, directory: Path, name: str) -> list[Path]:
        if self.os == "windows" and not name.lower().endswith(self.pathext):
            return [directory / f"{name}{ext}" for ext in self.pathext]
        return [directory / name]

    def find_in(self, directory: Path, name: str) -> Path | None:
        for candidate in self.candidates(directory, name):
            if _is_executable(candidate, self.os):
                return candidate
        return None

    def which_all(self, name: str) -> list[Path]:
        """Every distinct match on PATH; the first is the one that would run."""
        found: list[Path] = []
        seen: set[str] = set()
        for entry in self.path_entries:
            if not entry or not os.path.isabs(entry):
                continue
            match = self.find_in(Path(entry), name)
            if match is None:
                continue
            real = os.path.realpath(match)
            if real not in seen:
                seen.add(real)
                found.append(match)
        return found

    def which(self, name: str) -> Path | None:
        matches = self.which_all(name)
        return matches[0] if matches else None

    @cached_property
    def known_bin_dirs(self) -> list[Path]:
        """Where installers commonly put tools, whether or not PATH includes them."""
        if self.bin_dirs is not None:
            return list(self.bin_dirs)
        home = self.home
        dirs = [
            home / ".local" / "bin",
            home / ".cargo" / "bin",
            home / ".bun" / "bin",
            home / "go" / "bin",
            home / ".dotnet",
            home / ".pyenv" / "shims",
            home / ".volta" / "bin",
            home / "miniconda3" / "bin",
            home / "anaconda3" / "bin",
            home / "miniforge3" / "bin",
        ]
        if self.os == "macos":
            dirs += [
                Path("/opt/homebrew/bin"),
                Path("/usr/local/bin"),
                Path("/usr/local/go/bin"),
                home / "Library" / "pnpm",
            ]
        elif self.os == "linux":
            dirs += [
                Path("/usr/local/bin"),
                Path("/usr/local/go/bin"),
                Path("/snap/bin"),
                Path("/home/linuxbrew/.linuxbrew/bin"),
                home / ".local" / "share" / "pnpm",
            ]
        elif self.os == "windows":
            dirs += [
                home / "AppData" / "Roaming" / "npm",
                home / "scoop" / "shims",
                home / "miniconda3" / "Scripts",
                home / "anaconda3" / "Scripts",
                Path("C:/Program Files/Git/cmd"),
                Path("C:/Program Files/nodejs"),
                Path("C:/Program Files/Go/bin"),
            ]
        return dirs

    def system_info(self) -> SystemInfo:
        version = platform.release()
        name = {"macos": "macOS", "windows": "Windows", "linux": "Linux"}.get(self.os, "Unknown")
        if self.os == "macos":
            version = platform.mac_ver()[0] or version
        elif self.os == "windows":
            version = platform.version()
        elif self.os == "linux":
            try:
                release = platform.freedesktop_os_release()
                name = release.get("NAME", name)
                version = release.get("VERSION_ID", version)
            except OSError:
                pass
        return SystemInfo(
            os=self.os,
            os_name=name,
            os_version=version,
            architecture=platform.machine() or "unknown",
            shell=self.shell,
        )
