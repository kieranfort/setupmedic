# Contributing

## Set up

You need [uv](https://docs.astral.sh/uv/) and Node.js 20.19 or 22.13 and later.

```bash
uv sync
```

```bash
uv run python scripts/build_frontend.py
```

```bash
uv run devdoctor ui
```

To work on the interface with live reload, run the server on a fixed port:

```bash
uv run devdoctor ui --port 8765 --no-browser
```

In a second terminal, start Vite:

```bash
npm --prefix frontend run dev
```

Then open the link the first command printed, with the port changed to 5173.

Set `DEVDOCTOR_DATA_DIR` to a temporary folder to keep test data out of your own history.

## Check your work

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

```bash
npm --prefix frontend test && npm --prefix frontend run build
```

## Add a check

1. Write a function in the matching file in `src/devsetup_doctor/diagnostics/` and register it with `@check`. Yield a finding for each result, including the passing one.
2. Report only what was observed, and put it in `evidence`. If something couldn't be determined, return `SKIPPED` and say why.
3. Explain why it matters and what to do, in words a beginner can follow.
4. Add tests for the failing, passing and can't-tell cases.
5. Run `uv run python scripts/generate_check_docs.py`. A test fails if a check is missing from the documentation.

To explain a new error message, add a rule to `src/devsetup_doctor/explain/rules/`, with a real example of the output in its test.

## Rules that can't be broken

- Never run anything a project defines, and never build a command from text found in one. Commands are argument lists and go through `core/process.py`.
- Never open a `.env` file.
- Never record the value of an environment variable, a password or a token.
- Never change a file without a preview, approval and a backup.
- Never use the network by default.
