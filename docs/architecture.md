# Architecture

One engine produces findings. The command line and the graphical interface both display them, and neither contains any diagnostic logic.

```
CLI (cli.py) ─────────────┐
                          ├─ DoctorService ─┬─ engine ── checks ── probes, project files
React ── local API (api/) ┘   (service.py)  ├─ repairs (fixes/)
                                            ├─ explainer (explain/)
                                            ├─ reports (reports/)
                                            └─ history (SQLite)
```

## A scan

1. `core/engine.py` builds a `ScanContext`. It finds tools and reads project files only when a check asks for them, and each is done once.
2. Each function registered with `@check` receives the context and yields `Finding`s: a status, a severity, a confidence, the evidence, an explanation and a recommendation.
3. A check that crashes becomes a skipped finding, so one failure never hides the others.
4. Findings are sorted, and problems are grouped in the order they should be fixed. The result is saved to history and compared with the previous scan.

There's no overall score. The counts of passed, warning, failed and skipped checks are the summary.

## Source folders

| Folder | Contents |
| --- | --- |
| `core/` | Models, the check registry, the engine, settings, redaction, and the only code that starts processes |
| `probes/` | Finds tools and language versions, including those in version managers |
| `project/` | Reads project files. Never runs them |
| `diagnostics/` | The checks |
| `fixes/` | Plans, applies and verifies repairs |
| `explain/` | Rules that recognise error messages |
| `history/` | SQLite storage |
| `reports/` | HTML, Markdown and JSON output |
| `api/` | The local server and its protections |
| `web/dist/` | The compiled interface. Built, not committed |

In `frontend/src/`, `pages/` holds the screens, `components/` the shared parts, `services/` the API client and `styles/tokens.css` the colours and sizes. `types/index.ts` mirrors the Python models.

## A repair

A finding carries a hint, such as “create a virtual environment”. `fixes/planner.py` turns it into a plan. A plan is either automatic, with exact actions, or manual, with steps.

Only two kinds of action exist: creating a virtual environment and editing a small file. Applying one goes like this:

1. The client sends the plan's ID, the fingerprint of the preview, and the approval.
2. The project is scanned again and the plan rebuilt from the result. If the fingerprint differs, the repair is refused.
3. Files are backed up and the action runs.
4. The project is scanned once more. The repair counts as verified only if the original problem is gone.
5. The outcome is recorded, whatever it was.

The server never accepts a command or file content from the client.

## The local server

`devdoctor ui` starts Uvicorn on 127.0.0.1 with a random secret and opens a link containing it. [SECURITY.md](../SECURITY.md) lists the protections.

Scans run in a background thread. The client starts one and polls for progress.

## Offline data

Version support dates are in `diagnostics/lifecycle.py` and need updating as new versions come out. A version that isn't listed is reported as unknown.
