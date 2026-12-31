"""Opens the operating system's own folder chooser.

A web page can't learn the full path of a folder, and an endpoint that lists
folders would expose the whole disk. The native dialog avoids both: the user
picks one folder, and only that path is returned.
"""

from __future__ import annotations

from devsetup_doctor.core.environment import Environment
from devsetup_doctor.core.process import CommandRunner

_TITLE = "Choose a project folder"
_POWERSHELL = (
    "Add-Type -AssemblyName System.Windows.Forms;"
    "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
    "$d=New-Object System.Windows.Forms.FolderBrowserDialog;"
    f"$d.Description='{_TITLE}';"
    "$o=New-Object System.Windows.Forms.Form -Property @{TopMost=$true};"
    "if($d.ShowDialog($o) -eq 'OK'){[Console]::Write($d.SelectedPath)}"
)


def _command(env: Environment) -> list[str] | None:
    if env.os == "macos":
        script = (
            "tell current application to activate\n"
            f'POSIX path of (choose folder with prompt "{_TITLE}")'
        )
        return ["/usr/bin/osascript", "-e", script]
    if env.os == "windows":
        return ["powershell.exe", "-NoProfile", "-STA", "-Command", _POWERSHELL]
    if zenity := env.which("zenity"):
        return [str(zenity), "--file-selection", "--directory", f"--title={_TITLE}"]
    if kdialog := env.which("kdialog"):
        return [str(kdialog), "--title", _TITLE, "--getexistingdirectory", str(env.home)]
    return None


def pick_folder(env: Environment, runner: CommandRunner) -> tuple[bool, str | None]:
    """Returns (dialog available, chosen path or None if cancelled)."""
    command = _command(env)
    if command is None:
        return False, None
    result = runner.run(command, timeout=600)
    if result.outcome in ("not_found", "error"):
        return False, None
    path = result.stdout.rstrip("\r\n")
    return True, path if result.ok and path else None
