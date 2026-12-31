from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from enum import IntEnum
from pathlib import Path
from typing import Annotated, Any

import typer
from pydantic import BaseModel
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.text import Text

from devsetup_doctor import __version__, cli_output
from devsetup_doctor.core.engine import Progress as ProgressCallback
from devsetup_doctor.core.models import RepairOutcome, RepairPlan, Scan, ScanKind
from devsetup_doctor.project.detector import InvalidProject
from devsetup_doctor.reports import ReportFormat
from devsetup_doctor.service import DoctorService, NotFound, RepairRefused


class Exit(IntEnum):
    OK = 0
    PROBLEMS = 1  # A check failed, or an error wasn't recognised.
    USAGE = 2
    ERROR = 3  # The command itself couldn't finish.


app = typer.Typer(
    name="devdoctor",
    help="Understand why your code won't run, then fix it.",
    epilog="Exit codes: 0 no failures, 1 problems found, 2 incorrect usage, 3 couldn't finish.",
    no_args_is_help=False,
    add_completion=True,
    pretty_exceptions_enable=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)
out = Console(theme=cli_output.THEME, highlight=False)
err = Console(theme=cli_output.THEME, highlight=False, stderr=True)

ProjectPath = Annotated[
    Path, typer.Argument(help="The project folder.", show_default="current folder")
]
Json = Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")]
Quiet = Annotated[bool, typer.Option("--quiet", "-q", help="Only show problems and totals.")]
Verbose = Annotated[
    bool, typer.Option("--verbose", "-v", help="Show every check, with full explanations.")
]


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except (InvalidProject, NotFound, RepairRefused) as exc:
        err.print(Text("✕ ", style="bad").append(str(exc), style="default"))
        code = Exit.USAGE if isinstance(exc, InvalidProject) else Exit.ERROR
        raise typer.Exit(code) from exc


def _print_json(value: Any) -> None:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    typer.echo(json.dumps(value, indent=2, ensure_ascii=False))


@contextmanager
def _progress(show: bool) -> Iterator[ProgressCallback]:
    """Shown on stderr, so piping stdout stays clean."""
    if not show or not err.is_terminal:
        yield lambda message, done, total: None
        return
    columns = (
        SpinnerColumn(style="accent"),
        TextColumn("{task.description}"),
        BarColumn(bar_width=24, complete_style="accent", finished_style="accent"),
    )
    with Progress(*columns, console=err, transient=True) as progress:
        task = progress.add_task("Starting", total=None)
        yield lambda message, done, total: progress.update(
            task, description=message, completed=done, total=total
        )


def _scan(service: DoctorService, project: Path | None, show_progress: bool) -> Scan:
    with _progress(show_progress) as report:
        return service.scan_project(project, report) if project else service.scan_system(report)


def _finish(scan: Scan) -> None:
    if scan.counts.failed:
        raise typer.Exit(Exit.PROBLEMS)


def _interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


@app.callback(invoke_without_command=True)
def root(ctx: typer.Context) -> None:
    """Understand why your code won't run, then fix it."""
    if ctx.invoked_subcommand:
        return
    out.print(
        Text("DevSetup Doctor", style="bold").append(f"  {__version__}", style="not bold muted")
    )
    out.print("Understand why your code won't run, then fix it.\n")
    latest = DoctorService().latest_scan(ScanKind.SYSTEM)
    if latest:
        out.print(
            Text(
                f"Last environment scan, {latest.started_at.astimezone():%d %b %Y at %H:%M}",
                style="muted",
            )
        )
        out.print(cli_output.counts_line(latest.counts))
        out.print()
    for command, description in (
        ("devdoctor rescue", "Find out why the project in this folder won't run"),
        ("devdoctor scan", "Check this computer's developer tools"),
        ("devdoctor explain", "Explain an error message"),
        ("devdoctor ui", "Open the graphical interface"),
        ("devdoctor --help", "See every command"),
    ):
        out.print(Text(f"  {command:<20}", style="code").append(description, style="default"))


@app.command()
def scan(json_output: Json = False, quiet: Quiet = False, verbose: Verbose = False) -> None:
    """Check this computer's languages, tools and PATH."""
    with _errors():
        result = _scan(DoctorService(), None, not json_output)
        if json_output:
            _print_json(result)
        else:
            cli_output.scan(out, result, verbose=verbose, quiet=quiet)
        _finish(result)


@app.command()
def project(
    path: ProjectPath = Path("."),
    json_output: Json = False,
    quiet: Quiet = False,
    verbose: Verbose = False,
) -> None:
    """Check one project, without offering repairs."""
    with _errors():
        result = _scan(DoctorService(), path, not json_output)
        if json_output:
            _print_json(result)
        else:
            cli_output.scan(out, result, verbose=verbose, quiet=quiet)
        _finish(result)


def _apply(
    service: DoctorService, scan: Scan, plan: RepairPlan, *, yes: bool
) -> RepairOutcome | None:
    """Ask, apply and report. None means the user said no."""
    assert scan.project is not None  # noqa: S101 - only project scans have automatic plans
    if not yes and not typer.confirm("Make this change?", default=False):
        out.print(Text("Nothing was changed.\n", style="muted"))
        return None
    with err.status("Making the change and scanning again"):
        result = service.apply_repair(scan.project.path, plan.id, plan.fingerprint)
    out.print(cli_output.repair_result(result.record))
    out.print()
    return result.record.outcome


@app.command()
def rescue(
    path: ProjectPath = Path("."),
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show the repairs without offering to make them.")
    ] = False,
    json_output: Json = False,
    verbose: Verbose = False,
) -> None:
    """Find out why a project won't run, and go through the repairs."""
    with _errors():
        service = DoctorService()
        result = _scan(service, path, not json_output)
        plans = service.repair_plans(result)
        if json_output:
            _print_json(
                {
                    "scan": result.model_dump(mode="json"),
                    "repairs": [p.model_dump(mode="json") for p in plans],
                }
            )
            _finish(result)
            return
        cli_output.scan(out, result, verbose=verbose, quiet=False)
        if not plans:
            _finish(result)
            return
        out.print()
        out.rule(Text("Repairs", style="bold"), style="muted", align="left")
        interactive = _interactive() and not dry_run
        changed = False
        for plan in plans:
            out.print(cli_output.plan(plan))
            if plan.automatic and interactive:
                changed = _apply(service, result, plan, yes=False) is not None or changed
        if changed:
            assert result.project is not None  # noqa: S101
            latest = service.latest_scan(ScanKind.PROJECT, result.project.path)
            if latest:
                out.rule(Text("After repairs", style="bold"), style="muted", align="left")
                out.print(cli_output.counts_line(latest.counts))
                result = latest
        elif any(p.automatic for p in plans) and not interactive:
            out.print(
                Text(
                    "Nothing was changed. To make a repair: devdoctor fix PATH --apply ID",
                    style="muted",
                )
            )
        _finish(result)


@app.command()
def explain(
    text: Annotated[
        list[str] | None, typer.Argument(help="The error. Leave out to paste it or pipe it in.")
    ] = None,
    project_path: Annotated[
        Path | None,
        typer.Option("--project", "-p", help="Check the error against this project."),
    ] = None,
    json_output: Json = False,
) -> None:
    """Explain an error message.

    Pipe output in with: npm run build 2>&1 | devdoctor explain
    """
    message = " ".join(text or [])
    if not message or message == "-":
        if sys.stdin.isatty():
            end = "Ctrl+Z, then Enter" if sys.platform == "win32" else "Ctrl+D"
            err.print(Text(f"Paste the error, then press {end}.", style="muted"))
        message = sys.stdin.read()
    if not message.strip():
        err.print("There was no error message to explain.")
        raise typer.Exit(Exit.USAGE)
    with _errors():
        result = DoctorService().explain(message, str(project_path) if project_path else None)
    if json_output:
        _print_json(result)
    elif not result.recognised:
        out.print(result.message)
    else:
        for index, item in enumerate(result.explanations):
            if index:
                out.print()
                out.rule(style="muted")
            out.print(cli_output.explanation(item))
    if not result.recognised:
        raise typer.Exit(Exit.PROBLEMS)


@app.command()
def fix(
    path: ProjectPath = Path("."),
    apply: Annotated[
        str | None, typer.Option("--apply", metavar="ID", help="Make this repair.")
    ] = None,
    undo: Annotated[
        str | None, typer.Option("--undo", metavar="ID", help="Undo an earlier file change.")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Preview without changing anything.")
    ] = False,
    yes: Annotated[
        bool, typer.Option("--yes", "-y", help="Approve the repair given to --apply.")
    ] = False,
    json_output: Json = False,
) -> None:
    """List a project's repairs, or make one of them."""
    with _errors():
        service = DoctorService()
        if undo:
            record = service.undo_repair(undo)
            if json_output:
                _print_json(record)
            else:
                out.print(cli_output.repair_result(record))
            return
        result = _scan(service, path, not json_output)
        plans = service.repair_plans(result)
        if not apply:
            if json_output:
                _print_json([p.model_dump(mode="json") for p in plans])
                return
            for plan in plans:
                out.print(cli_output.plan(plan))
            if not plans:
                out.print("There's nothing to repair.")
            elif any(p.automatic for p in plans):
                out.print(Text("To make a repair: devdoctor fix PATH --apply ID", style="muted"))
            return
        selected = next((p for p in plans if p.id == apply), None)
        if selected is None:
            raise NotFound(
                f"This project has no repair called “{apply}”. Run `devdoctor fix` to list them."
            )
        if not selected.automatic or dry_run:
            if json_output:
                _print_json(selected)
            else:
                out.print(cli_output.plan(selected))
                if dry_run:
                    out.print(Text("Preview only. Nothing was changed.", style="muted"))
            if not selected.automatic and not dry_run:
                raise typer.Exit(Exit.ERROR)
            return
        if json_output:
            if not yes:
                raise RepairRefused("Add --yes to approve the repair when using --json.")
            assert result.project is not None  # noqa: S101
            done = service.apply_repair(result.project.path, selected.id, selected.fingerprint)
            _print_json(done.record)
            outcome: RepairOutcome | None = done.record.outcome
        else:
            out.print(cli_output.plan(selected))
            if not yes and not _interactive():
                raise RepairRefused("Add --yes to approve the repair when not using a terminal.")
            outcome = _apply(service, result, selected, yes=yes)
        if outcome == RepairOutcome.FAILED:
            raise typer.Exit(Exit.ERROR)
        if outcome == RepairOutcome.NOT_VERIFIED:
            raise typer.Exit(Exit.PROBLEMS)


@app.command()
def report(
    path: Annotated[
        Path | None, typer.Argument(help="A project folder. Leave out to report on this computer.")
    ] = None,
    format: Annotated[
        ReportFormat, typer.Option("--format", "-f", help="The file format.")
    ] = ReportFormat.MARKDOWN,
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help="Save to this file instead of printing.")
    ] = None,
    scan_id: Annotated[
        str | None, typer.Option("--scan", help="Use a scan from your history.")
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Replace the file if it exists.")] = False,
    no_redact: Annotated[
        bool, typer.Option("--no-redact", help="Keep usernames and full paths.")
    ] = False,
) -> None:
    """Create a report you can share."""
    with _errors():
        if output and output.exists() and not force:
            err.print(f"{output} already exists. Add --force to replace it.")
            raise typer.Exit(Exit.USAGE)
        service = DoctorService()
        result = service.get_scan(scan_id) if scan_id else _scan(service, path, True)
        text = service.report(result, format, redact=False if no_redact else None)
        if output is None:
            typer.echo(text, nl=False)
            return
        try:
            output.write_text(text, encoding="utf-8")
        except OSError as exc:
            err.print(f"The report couldn't be saved: {exc.strerror}.")
            raise typer.Exit(Exit.ERROR) from exc
        err.print(Text("✓ ", style="ok").append(f"Saved {output}", style="default"))


@app.command()
def history(
    query: Annotated[str, typer.Option("--search", "-s", help="Find a project or finding.")] = "",
    limit: Annotated[int, typer.Option("--limit", "-n", min=1, max=200)] = 20,
    clear: Annotated[
        bool, typer.Option("--clear", help="Delete all scans and repair records.")
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Don't ask before clearing.")] = False,
    json_output: Json = False,
) -> None:
    """Show past scans."""
    service = DoctorService()
    if clear:
        if not yes:
            typer.confirm("Delete all scans, repair records and file backups?", abort=True)
        count = service.clear_history()
        out.print(f"Deleted {count} {'scan' if count == 1 else 'scans'}.")
        return
    scans = service.repository.list_scans(query=query, limit=limit)
    if json_output:
        _print_json([s.model_dump(mode="json") for s in scans])
        return
    if not scans:
        out.print("No scans match that." if query else "No scans yet. Start with: devdoctor scan")
        return
    for item in scans:
        line = Text(f"{item.started_at.astimezone():%d %b %Y %H:%M}  ", style="muted")
        line.append(f"{item.name}  ", style="bold default")
        line.append_text(cli_output.counts_line(item.counts))
        out.print(line)
        for resolved in item.resolved_findings:
            out.print(
                Text("  ✓ Resolved: ", style="ok").append_text(
                    cli_output.prose(resolved.title, "default")
                )
            )
        for new in item.new_findings:
            out.print(
                Text("  ! New: ", style="warn").append_text(cli_output.prose(new.title, "default"))
            )
        out.print(Text(f"  {item.id}", style="muted"))


@app.command()
def ui(
    port: Annotated[
        int,
        typer.Option(
            "--port", help="Use this port.", min=0, max=65535, show_default="any free port"
        ),
    ] = 0,
    no_browser: Annotated[
        bool, typer.Option("--no-browser", help="Print the link without opening it.")
    ] = False,
) -> None:
    """Open the graphical interface in your browser."""
    from devsetup_doctor.api.server import PortUnavailable, serve

    def ready(url: str) -> None:
        out.print(Text("DevSetup Doctor is running", style="bold"))
        # Printed unstyled and unwrapped so the link can be copied whole.
        typer.echo(url)
        out.print(Text("This link is private to you. Press Ctrl+C to stop.", style="muted"))

    try:
        serve(DoctorService(), port=port, open_browser=not no_browser, on_ready=ready)
    except PortUnavailable as exc:
        err.print(f"{exc} Leave out --port to use any free port.")
        raise typer.Exit(Exit.ERROR) from exc
    except KeyboardInterrupt:
        pass


@app.command()
def version(json_output: Json = False) -> None:
    """Show the version."""
    python = ".".join(map(str, sys.version_info[:3]))
    if json_output:
        _print_json({"version": __version__, "python": python})
    else:
        out.print(f"devdoctor {__version__} (Python {python})")


def main() -> None:
    # Windows may default to an encoding without the marks used here.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    app()


if __name__ == "__main__":
    main()
