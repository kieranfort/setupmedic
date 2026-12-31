# SetupMedic

Understand why your code won't run, then fix it safely.

SetupMedic checks your developer tools and projects, shows the evidence for each problem it finds, and helps you repair it. It runs on your own computer, works offline, and has a graphical interface and a command line that share the same results.

![The overview, listing four problems that could stop a project from running](docs/images/overview-light.jpg)

## What it does

- **Checks your computer.** Finds 22 common languages and tools, which copy of each one your terminal uses, conflicting versions, broken PATH entries, and versions that no longer get security fixes.
- **Rescues a project.** Reads the project's configuration and compares it with what's installed: language versions, virtual environments, missing or mismatched packages, lockfiles, conflicting package managers, and files that shouldn't be committed.
- **Explains errors.** Matches pasted terminal output against 34 built-in rules, and can check the cause against your project.
- **Repairs with your approval.** Creates virtual environments and makes small file edits after showing you exactly what will change. Everything else comes as steps to follow.
- **Keeps a history.** Shows what's new and what was resolved since the last scan.
- **Exports reports** as HTML, Markdown or JSON, with personal details removed by default.

![The repairs for a project in dark mode](docs/images/fixes-dark.jpg)

## Install

SetupMedic isn't on PyPI yet, so install it from this repository. You need [uv](https://docs.astral.sh/uv/) and, to build the interface once, [Node.js](https://nodejs.org/) 20.19 or 22.13 and later.

```bash
git clone https://github.com/kieranfort/setupmedic.git && cd setupmedic
```

```bash
uv run --no-project scripts/build_frontend.py
```

```bash
uv tool install .
```

This adds the `setupmedic` command. Packages built with `uv build` already contain the interface, so people who install one of those need only Python 3.11 or later:

```bash
pipx install dist/setupmedic-0.1.0-py3-none-any.whl
```

## Use

Open the graphical interface:

```bash
setupmedic ui
```

Or stay in the terminal. In a project that won't run:

```bash
setupmedic rescue
```

| Command | What it does |
| --- | --- |
| `setupmedic` | Summarises this computer and suggests what to do next |
| `setupmedic scan` | Checks languages, tools and PATH |
| `setupmedic project [PATH]` | Checks a project |
| `setupmedic rescue [PATH]` | Checks a project, then goes through the repairs |
| `setupmedic explain [TEXT]` | Explains an error. Reads piped input too |
| `setupmedic fix [PATH]` | Lists repairs. `--apply ID` makes one, `--dry-run` previews it, `--undo ID` reverses a file edit |
| `setupmedic report [PATH]` | Creates a report. `--format json\|markdown\|html`, `--output FILE` |
| `setupmedic history` | Shows past scans. `--clear` deletes them |
| `setupmedic ui` | Opens the graphical interface |
| `setupmedic version` | Shows the version |

Every command has `--help`. Those that print results also have `--json`. `scan` and `project` have `--quiet` and `--verbose`.

```bash
npm run build 2>&1 | setupmedic explain --project .
```

Exit codes, for scripts:

| Code | Meaning |
| --- | --- |
| 0 | No failures. There may be warnings |
| 1 | Problems were found, or an error wasn't recognised |
| 2 | Incorrect usage |
| 3 | It couldn't finish |

In the graphical interface, press <kbd>?</kbd> to see the keyboard shortcuts.

## Supported systems

macOS, Windows and Linux, with Python 3.11 to 3.14. Python and JavaScript projects get the full set of checks. Go, Rust, Java, .NET and Docker projects are recognised and get basic checks only. [Diagnostic support](docs/diagnostics.md) lists every check and its limits.

## Privacy and safety

- Nothing is uploaded. There are no accounts, analytics or telemetry.
- `.env` files are never opened. Only their existence, and whether Git tracks them, is checked.
- Your project's code and scripts are never run.
- Nothing changes until you approve it, and existing files are backed up first.
- The interface is served only to your own computer, and only to the browser window you opened from the launch link.
- The optional vulnerability checks are the only feature that uses the network. They're off until you turn them on, and need pip-audit or OSV-Scanner.

[PRIVACY.md](PRIVACY.md) and [SECURITY.md](SECURITY.md) have the details.

## Troubleshooting

**“This window isn't connected.”** Each launch has its own private link. Go back to the terminal and open the newest one.

**“The interface hasn't been built.”** You're running from source. Run `uv run --no-project scripts/build_frontend.py`.

**A tool is installed but reported as missing.** The app sees the PATH of the terminal that started it. Open a new terminal, run `setupmedic scan` again, and compare with `which NAME` (`where NAME` on Windows).

**A tool is reported as not working because it was slow.** Raise “Wait for each tool” in Settings.

**The folder chooser doesn't open on Linux.** It needs zenity or kdialog. You can always type the path instead.

**Repairs are turned off.** SetupMedic refuses to change files when run as root or as an administrator. Start it as your normal user.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). [Architecture](docs/architecture.md) explains how the code fits together.

## Licence

[MIT](LICENSE)
