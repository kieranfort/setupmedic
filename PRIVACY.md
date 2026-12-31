# Privacy

DevSetup Doctor has no accounts, analytics or telemetry, and no server. Nothing it learns leaves your computer unless you export a report and share it.

## What it reads

- The versions and locations of supported tools, and the folders on your PATH.
- Configuration files in projects you choose, such as `package.json`, `pyproject.toml` and lockfiles.
- The names and versions of installed packages.
- Whether Git has a name and email set. The values aren't recorded.

It doesn't read your source code. It never opens `.env` files: it checks only whether they exist and whether Git tracks them. It doesn't record the values of environment variables.

## What it stores

Scans, repair records, settings, and backups of files it edited, all in one folder that only your user can open:

| System | Folder |
| --- | --- |
| macOS | `~/Library/Application Support/devsetup-doctor` |
| Linux | `~/.local/share/devsetup-doctor` |
| Windows | `%LOCALAPPDATA%\devsetup-doctor` |

Text you paste into “Explain an error” isn't stored.

You can turn history off, choose how long it's kept, or clear it in Settings. `devdoctor history --clear` also clears it. Deleting the folder removes everything.

## Reports

By default a report replaces your username, home folder and project path, along with email addresses and anything that looks like a password, token or key. No automatic method catches everything, so read a report before you share it.

## When it uses the network

Only for “Look for known vulnerabilities online”, which is off until you turn it on in Settings. It runs pip-audit or OSV-Scanner if you've installed them. They send the names and versions of a project's packages to public vulnerability databases.

Links to documentation open in your browser only when you select them.
