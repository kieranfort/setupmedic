from __future__ import annotations

from collections.abc import Iterable, Sequence


def plural(count: int, singular: str, many: str | None = None) -> str:
    return f"{count} {singular if count == 1 else many or singular + 's'}"


def listing(items: Iterable[str], limit: int = 8) -> str:
    values: Sequence[str] = list(items)
    shown = ", ".join(values[:limit])
    extra = len(values) - limit
    return f"{shown} and {extra} more" if extra > 0 else shown
