"""Decides whether a repair worked by looking at a fresh scan."""

from __future__ import annotations

from devsetup_doctor.core.models import (
    Evidence,
    Finding,
    RepairOutcome,
    RepairPlan,
    Scan,
    Status,
)

_LABELS = {
    Status.PASSED: "Passed",
    Status.WARNING: "Still a warning",
    Status.FAILED: "Still failing",
    Status.SKIPPED: "Couldn't be checked",
    Status.NOT_APPLICABLE: "No longer applies",
}


def _after(finding_id: str, scan: Scan) -> Finding | None:
    exact = next((f for f in scan.findings if f.id == finding_id), None)
    if exact:
        return exact
    # A check that reports problems under a key usually passes without one.
    check_id = finding_id.split(":")[0]
    return next((f for f in scan.findings if f.check_id == check_id), None)


def verify(plan: RepairPlan, scan: Scan) -> tuple[RepairOutcome, str, list[Evidence]]:
    """Only an explicit pass counts; a check that vanished or was skipped doesn't."""
    evidence: list[Evidence] = []
    passed = 0
    for finding_id in plan.finding_ids:
        after = _after(finding_id, scan)
        if after is None:
            evidence.append(Evidence(label=finding_id, value="No result"))
            continue
        passed += after.status == Status.PASSED
        evidence.append(Evidence(label=after.title, value=_LABELS[after.status]))
    if passed == len(plan.finding_ids):
        return (
            RepairOutcome.VERIFIED,
            "The project was scanned again and the problem is gone.",
            evidence,
        )
    return (
        RepairOutcome.NOT_VERIFIED,
        "The change was made, but a new scan didn't confirm that the problem is fixed.",
        evidence,
    )
