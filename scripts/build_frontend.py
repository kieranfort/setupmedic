"""Builds the interface into the Python package. Needs Node.js 20.19 or later."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    npm = shutil.which("npm")
    if npm is None:
        print("npm wasn't found. Install Node.js 20.19 or later.", file=sys.stderr)
        return 1
    for command in (["ci"], ["run", "build"]):
        subprocess.run([npm, *command], cwd=ROOT / "frontend", check=True)
    print("Built src/devsetup_doctor/web/dist")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
