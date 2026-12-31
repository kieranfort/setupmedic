"""The only place in the application that starts another process.

Every call takes an argument list (never a shell string), has a timeout and a
cap on captured output, gets no stdin, and by default runs from the filesystem
root so that files in a project directory cannot influence the tool being run.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, Literal

DEFAULT_TIMEOUT = 8.0
MAX_OUTPUT_BYTES = 256 * 1024

Outcome = Literal["ok", "nonzero", "timeout", "not_found", "error"]

# Keep probed tools quiet, offline and non-interactive.
_OVERRIDES = {
    "COREPACK_ENABLE_NETWORK": "0",
    "COREPACK_ENABLE_DOWNLOAD_PROMPT": "0",
    "NPM_CONFIG_UPDATE_NOTIFIER": "false",
    "NO_UPDATE_NOTIFIER": "1",
    "PIP_DISABLE_PIP_VERSION_CHECK": "1",
    "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
    "DOTNET_NOLOGO": "1",
    "DOTNET_SKIP_FIRST_TIME_EXPERIENCE": "1",
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_OPTIONAL_LOCKS": "0",
    "PYTHONIOENCODING": "utf-8",
    "PYTHONDONTWRITEBYTECODE": "1",
    "NO_COLOR": "1",
}
# Settings that could make a probed interpreter load unexpected code.
_REMOVED = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "NODE_OPTIONS", "NODE_PATH", "GIT_DIR")


@dataclass(frozen=True)
class CommandResult:
    argv: tuple[str, ...]
    outcome: Outcome
    returncode: int | None = None
    stdout: str = ""
    stderr: str = ""
    truncated: bool = False

    @property
    def ok(self) -> bool:
        return self.outcome == "ok"

    @property
    def text(self) -> str:
        """Combined output; several tools print their version to stderr."""
        return (self.stdout + "\n" + self.stderr).strip()


class _Collector(threading.Thread):
    """Drains a pipe, keeping only the first ``limit`` bytes."""

    def __init__(self, stream: IO[bytes], limit: int) -> None:
        super().__init__(daemon=True)
        self._stream = stream
        self._limit = limit
        self._chunks: list[bytes] = []
        self._size = 0
        self.truncated = False

    def run(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            while chunk := self._stream.read(8192):
                room = self._limit - self._size
                if room > 0:
                    self._chunks.append(chunk[:room])
                    self._size += min(len(chunk), room)
                if len(chunk) > room:
                    self.truncated = True

    def text(self) -> str:
        return b"".join(self._chunks).decode("utf-8", errors="replace").replace("\r\n", "\n")


def _kill(process: subprocess.Popen[bytes]) -> None:
    with contextlib.suppress(OSError):
        if sys.platform == "win32":
            process.kill()
        else:
            os.killpg(process.pid, signal.SIGKILL)
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(timeout=2)


class CommandRunner:
    def __init__(self, path: str | None = None, timeout: float = DEFAULT_TIMEOUT) -> None:
        self._path = path
        self.timeout = timeout

    def _env(self) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if k.upper() not in _REMOVED}
        env.update(_OVERRIDES)
        if self._path is not None:
            env["PATH"] = self._path
        return env

    def run(
        self,
        argv: Sequence[str | Path],
        *,
        timeout: float | None = None,
        cwd: Path | None = None,
        max_output: int = MAX_OUTPUT_BYTES,
    ) -> CommandResult:
        args = tuple(str(a) for a in argv)
        options: dict[str, Any] = {}
        if sys.platform == "win32":
            options["creationflags"] = subprocess.CREATE_NO_WINDOW
        else:
            options["start_new_session"] = True
        try:
            process = subprocess.Popen(
                args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=cwd or Path.home().anchor,
                env=self._env(),
                shell=False,
                **options,
            )
        except FileNotFoundError:
            return CommandResult(args, "not_found")
        except (OSError, ValueError) as exc:
            return CommandResult(args, "error", stderr=type(exc).__name__)

        assert process.stdout is not None and process.stderr is not None  # noqa: S101
        out = _Collector(process.stdout, max_output)
        err = _Collector(process.stderr, max_output)
        out.start()
        err.start()
        deadline = time.monotonic() + (timeout or self.timeout)
        timed_out = False
        try:
            process.wait(timeout=max(0.01, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill(process)
        # A grandchild may still hold the pipes open; do not wait on it forever.
        out.join(timeout=1)
        err.join(timeout=1)
        for collector, stream in ((out, process.stdout), (err, process.stderr)):
            if not collector.is_alive():
                stream.close()
        outcome: Outcome = (
            "timeout" if timed_out else "ok" if process.returncode == 0 else "nonzero"
        )
        return CommandResult(
            args,
            outcome,
            None if timed_out else process.returncode,
            out.text(),
            err.text(),
            out.truncated or err.truncated,
        )


def is_elevated() -> bool:
    if sys.platform == "win32":
        import ctypes

        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError):
            return False
    return os.geteuid() == 0
