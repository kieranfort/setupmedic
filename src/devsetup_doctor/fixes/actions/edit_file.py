from __future__ import annotations

import contextlib
import difflib
import hashlib
import os
import shutil
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from devsetup_doctor.core.models import ActionPreview
from devsetup_doctor.fixes.actions.base import ActionError, ActionResult, ApplyContext


def file_hash(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return None


def write_atomically(path: Path, data: bytes) -> None:
    """Replace a file in one step so an interruption can't leave half of it."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        if path.exists():
            shutil.copymode(path, temporary)
        else:
            os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


@dataclass(frozen=True)
class EditFile:
    """Replaces the contents of one small text file at the top of a project."""

    root: Path
    name: str
    before: str | None  # None when the file will be created.
    after: str
    summary: str

    @property
    def target(self) -> Path:
        return self.root / self.name

    def preview(self) -> ActionPreview:
        diff = difflib.unified_diff(
            (self.before or "").splitlines(),
            self.after.splitlines(),
            fromfile=self.name if self.before is not None else "(new file)",
            tofile=self.name,
            lineterm="",
        )
        return ActionPreview(
            type="file", summary=self.summary, path=str(self.target), diff="\n".join(diff)
        )

    def state(self) -> str:
        return f"{self.target}|{file_hash(self.target)}|{self.after}"

    def apply(self, context: ApplyContext) -> ActionResult:
        if self.target.is_symlink():
            raise ActionError(f"{self.name} is a link to another file, so it wasn't changed.")
        original = self.target.read_bytes() if self.target.exists() else None
        current = original.decode("utf-8").replace("\r\n", "\n") if original is not None else None
        if current != self.before:
            raise ActionError(f"{self.name} changed after the preview, so nothing was changed.")
        backup: Path | None = None
        if original is not None:
            context.backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            backup = context.backup_dir / f"{uuid.uuid4().hex}-{self.name.lstrip('.')}"
            backup.write_bytes(original)
        text = self.after
        if original is not None and b"\r\n" in original:
            text = text.replace("\n", "\r\n")
        try:
            write_atomically(self.target, text.encode("utf-8"))
        except OSError as exc:
            raise ActionError(f"{self.name} couldn't be written ({exc.strerror}).") from exc
        verb = "Updated" if original is not None else "Created"
        return ActionResult(f"{verb} {self.name}.", self.target, backup, file_hash(self.target))
