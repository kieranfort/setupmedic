"""Rewrites the table in docs/diagnostics.md from the check registry."""

from __future__ import annotations

from pathlib import Path

from devsetup_doctor import diagnostics

START, END = "<!-- checks:start -->", "<!-- checks:end -->"


def main() -> None:
    path = Path(__file__).resolve().parent.parent / "docs" / "diagnostics.md"
    rows = ["| Check | ID | Scan | Network |", "| --- | --- | --- | --- |"]
    for check in diagnostics.load():
        network = "Yes, off by default" if check.network else "No"
        rows.append(
            f"| {check.title} | `{check.id}` | {check.scope.value.capitalize()} | {network} |"
        )
    text = path.read_text(encoding="utf-8")
    before, after = text.split(START)[0], text.split(END)[1]
    path.write_text(f"{before}{START}\n" + "\n".join(rows) + f"\n{END}{after}", encoding="utf-8")


if __name__ == "__main__":
    main()
