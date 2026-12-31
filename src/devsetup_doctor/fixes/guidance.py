"""Operating-system-specific wording for steps the user carries out."""

from __future__ import annotations

import shlex

from devsetup_doctor.core.environment import Environment
from devsetup_doctor.core.models import RepairStep


def quote(env: Environment, text: str) -> str:
    if env.os == "windows":
        return f'"{text}"' if " " in text else text
    return shlex.quote(text)


def activate_command(env: Environment, venv: str = ".venv") -> str:
    if env.os == "windows":
        return f"{venv}\\Scripts\\Activate.ps1"
    suffix = {"fish": ".fish", "csh": ".csh", "tcsh": ".csh"}.get(env.shell or "", "")
    return f"source {venv}/bin/activate{suffix}"


def profile_file(env: Environment) -> str:
    if env.shell == "zsh":
        return "~/.zshrc"
    if env.shell == "fish":
        return "~/.config/fish/config.fish"
    if env.shell == "bash":
        return "~/.bash_profile" if env.os == "macos" else "~/.bashrc"
    return "~/.profile"


def add_to_path(env: Environment, directory: str) -> list[RepairStep]:
    if env.os == "windows":
        return [
            RepairStep(
                title="Open the PATH editor",
                detail="Search the Start menu for “Edit environment variables for your account”, then select Path and Edit.",
            ),
            RepairStep(title="Add this folder", detail=directory),
            RepairStep(title="Open a new terminal", detail="Open terminals keep the old PATH."),
        ]
    home = str(env.home)
    shown = "$HOME" + directory[len(home) :] if directory.startswith(home + "/") else directory
    line = f'fish_add_path "{shown}"' if env.shell == "fish" else f'export PATH="{shown}:$PATH"'
    return [
        RepairStep(
            title=f"Add this line to the end of {profile_file(env)}",
            detail="Open the file in any text editor.",
            command=line,
        ),
        RepairStep(title="Open a new terminal", detail="Open terminals keep the old PATH."),
    ]


def install_python(env: Environment, version: str) -> list[RepairStep]:
    """``version`` is a minor version such as 3.13."""
    steps = []
    if env.which("uv"):
        steps.append(
            RepairStep(
                title=f"Install Python {version} with uv",
                detail="uv is already installed. This adds a separate copy and changes nothing else.",
                command=f"uv python install {version}",
            )
        )
    elif env.which("pyenv"):
        steps.append(
            RepairStep(
                title=f"Install Python {version} with pyenv", command=f"pyenv install {version}"
            )
        )
    elif env.os == "macos" and env.which("brew"):
        steps.append(
            RepairStep(
                title=f"Install Python {version} with Homebrew",
                command=f"brew install python@{version}",
            )
        )
    elif env.os == "windows" and env.which("winget"):
        steps.append(
            RepairStep(
                title=f"Install Python {version} with winget",
                command=f"winget install Python.Python.{version}",
            )
        )
    else:
        steps.append(
            RepairStep(
                title=f"Download Python {version}",
                detail="Get the installer from https://www.python.org/downloads/. On Linux, use your distribution's package manager.",
            )
        )
    steps.append(
        RepairStep(title="Scan again", detail="The new version is detected automatically.")
    )
    return steps


def node_steps(
    env: Environment, version: str, *, installed: bool, path: str = ""
) -> list[RepairStep]:
    """``version`` is a major version, or empty for the current LTS release."""
    # A version manager can only switch to versions that it installed itself.
    nvm = ".nvm" in path if installed else (env.home / ".nvm").is_dir()
    if nvm:
        target = version or "--lts"
        steps = [
            RepairStep(
                title="Switch this terminal" if installed else "Install it with nvm",
                command=f"nvm {'use' if installed else 'install'} {target}",
            )
        ]
        if version:
            steps.append(
                RepairStep(
                    title="Make it the default, if you want",
                    detail="New terminals will use this version for every project.",
                    command=f"nvm alias default {version}",
                )
            )
        return steps
    for manager in ("fnm", "volta"):
        if env.which(manager) and (not installed or manager in path.lower()):
            verb = "install" if manager == "volta" else "use" if installed else "install"
            package = f"node@{version or 'lts'}" if manager == "volta" else version or "--lts"
            return [RepairStep(title=f"Use {manager}", command=f"{manager} {verb} {package}")]
    if installed and path:
        directory = path.rsplit("\\" if env.os == "windows" else "/", 1)[0]
        return [
            RepairStep(
                title="Put this version first on PATH",
                detail="It's already installed, but another version is found before it.",
            ),
            *add_to_path(env, directory),
        ]
    return [
        RepairStep(
            title="Install Node.js",
            detail=f"Download {'version ' + version if version else 'the LTS release'} from https://nodejs.org/en/download. A version manager such as nvm or fnm lets you keep several versions.",
        ),
        RepairStep(title="Open a new terminal and scan again"),
    ]
