"""Check registration.

A check is a function that receives a ``ScanContext`` and yields ``Finding``
objects. Decorating it with ``@check`` is all that is needed to include it in
scans, settings and documentation.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from devsetup_doctor.core.models import (
    Category,
    Confidence,
    Evidence,
    Finding,
    RepairHint,
    ScanKind,
    Severity,
    Status,
    Topic,
)

if TYPE_CHECKING:
    from devsetup_doctor.core.context import ScanContext

CheckFunction = Callable[["ScanContext"], Iterable[Finding]]


@dataclass(frozen=True)
class Check:
    id: str
    title: str
    category: Category
    topic: Topic
    scope: ScanKind
    run: CheckFunction
    network: bool = False

    def finding(
        self,
        status: Status,
        title: str,
        description: str,
        *,
        key: str | None = None,
        severity: Severity = Severity.INFO,
        confidence: Confidence = Confidence.CONFIRMED,
        evidence: Iterable[tuple[str, object]] = (),
        explanation: str = "",
        recommendation: str = "",
        docs_url: str | None = None,
        repair: RepairHint | None = None,
        topic: Topic | None = None,
    ) -> Finding:
        return Finding(
            id=f"{self.id}:{key}" if key else self.id,
            check_id=self.id,
            category=self.category,
            topic=topic or self.topic,
            title=title,
            description=description,
            status=status,
            severity=severity,
            confidence=confidence,
            evidence=[Evidence(label=label, value=str(value)) for label, value in evidence],
            explanation=explanation,
            recommendation=recommendation,
            docs_url=docs_url,
            repair=repair,
        )


class Registry:
    def __init__(self) -> None:
        self._checks: dict[str, Check] = {}

    def add(self, item: Check) -> None:
        if item.id in self._checks:
            raise ValueError(f"Duplicate check id: {item.id}")
        self._checks[item.id] = item

    def __iter__(self) -> Iterator[Check]:
        return iter(self._checks.values())

    def __len__(self) -> int:
        return len(self._checks)

    def get(self, check_id: str) -> Check:
        return self._checks[check_id]

    def select(self, scope: ScanKind, disabled: Iterable[str] = ()) -> list[Check]:
        off = set(disabled)
        return [
            c
            for c in self._checks.values()
            if c.scope == scope and c.id not in off and c.category.value not in off
        ]


registry = Registry()

BoundCheck = Callable[[Check, "ScanContext"], Iterable[Finding]]


def check(
    check_id: str,
    title: str,
    *,
    category: Category,
    topic: Topic,
    scope: ScanKind,
    network: bool = False,
    into: Registry = registry,
) -> Callable[[BoundCheck], BoundCheck]:
    """Register ``fn(check, context)`` as a diagnostic."""

    def decorate(fn: BoundCheck) -> BoundCheck:
        item: Check

        def run(context: ScanContext) -> Iterable[Finding]:
            return fn(item, context)

        item = Check(check_id, title, category, topic, scope, run, network)
        into.add(item)
        return fn

    return decorate
