"""npm version ranges, implemented from the node-semver grammar.

Python's ``packaging`` follows PEP 440, which reads ``^1.2``, ``1.x`` and
pre-releases differently from npm, so the two cannot share an implementation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

Version = tuple[int, int, int, tuple[tuple[int, int, str], ...]]

_VERSION = re.compile(r"^[v=\s]*(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")
_PARTIAL = re.compile(
    r"^[v=\s]*(\d+|[xX*])(?:\.(\d+|[xX*]))?(?:\.(\d+|[xX*]))?"
    r"(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)
# Sorts after every pre-release of the same version.
_RELEASE: tuple[tuple[int, int, str], ...] = ((2, 0, ""),)


class InvalidRange(ValueError):
    pass


def _prerelease(text: str | None) -> tuple[tuple[int, int, str], ...]:
    if not text:
        return _RELEASE
    return tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in text.split("."))


def parse_version(text: str) -> Version | None:
    match = _VERSION.match(text.strip())
    if not match:
        return None
    return (int(match[1]), int(match[2]), int(match[3]), _prerelease(match[4]))


@dataclass(frozen=True)
class _Comparator:
    op: str
    version: Version

    def matches(self, v: Version) -> bool:
        return {
            ">": v > self.version,
            ">=": v >= self.version,
            "<": v < self.version,
            "<=": v <= self.version,
            "=": v == self.version,
        }[self.op]


def _partial(text: str) -> tuple[int | None, int | None, int | None, str | None]:
    if text in ("", "*", "x", "X"):
        return None, None, None, None
    match = _PARTIAL.match(text)
    if not match:
        raise InvalidRange(text)
    parts = [int(p) if p and p.isdigit() else None for p in match.groups()[:3]]
    if parts[0] is None:
        parts = [None, None, None]
    elif parts[1] is None:
        parts[2] = None
    return parts[0], parts[1], parts[2], match[4]


def _lower(major: int, minor: int | None, patch: int | None, pre: str | None = None) -> Version:
    return (major, minor or 0, patch or 0, _prerelease(pre))


def _ceiling(major: int, minor: int = 0, patch: int = 0) -> Version:
    """The lowest possible pre-release, so ``<2.0.0-0`` excludes 2.0.0-beta."""
    return (major, minor, patch, ((0, 0, ""),))


def _expand(op: str, text: str) -> list[_Comparator]:
    major, minor, patch, pre = _partial(text)
    if major is None:
        return [] if op in ("", "=", ">=", "<=", "^", "~") else [_Comparator("<", _ceiling(0))]
    low = _lower(major, minor, patch, pre)
    if op == "^":
        if major > 0 or minor is None:
            high = _ceiling(major + 1)
        elif minor > 0 or patch is None:
            high = _ceiling(0, minor + 1)
        else:
            high = _ceiling(0, 0, patch + 1)
        return [_Comparator(">=", low), _Comparator("<", high)]
    if op == "~":
        high = _ceiling(major + 1) if minor is None else _ceiling(major, minor + 1)
        return [_Comparator(">=", low), _Comparator("<", high)]

    partial = minor is None or patch is None
    next_up = _ceiling(major + 1) if minor is None else _ceiling(major, minor + 1)
    if op in ("", "="):
        if partial:
            return [_Comparator(">=", low), _Comparator("<", next_up)]
        return [_Comparator("=", low)]
    if partial and op == ">":
        return [_Comparator(">=", next_up)]
    if partial and op == "<=":
        return [_Comparator("<", next_up)]
    if partial and op == "<":
        return [_Comparator("<", _ceiling(major, minor or 0))]
    return [_Comparator(op, low)]


def _parse_set(text: str) -> list[_Comparator]:
    text = text.strip()
    hyphen = re.match(r"^(\S+)\s+-\s+(\S+)$", text)
    if hyphen:
        return _expand(">=", hyphen[1]) + _expand("<=", hyphen[2])
    text = re.sub(r"(>=|<=|>|<|=|\^|~>?)\s+", r"\1", text)
    comparators: list[_Comparator] = []
    for token in text.split():
        match = re.match(r"^(>=|<=|>|<|=|\^|~>?)?(.*)$", token)
        assert match is not None  # noqa: S101 - the pattern accepts any string
        op = "~" if match[1] == "~>" else match[1] or ""
        comparators += _expand(op, match[2])
    return comparators


def _set_matches(comparators: list[_Comparator], version: Version) -> bool:
    if not all(c.matches(version) for c in comparators):
        return False
    if version[3] == _RELEASE:
        return True
    # npm only accepts a pre-release when the range names one for the same x.y.z.
    return any(
        c.version[:3] == version[:3] and c.version[3] not in (_RELEASE, ((0, 0, ""),))
        for c in comparators
    )


def satisfies(version: str, spec: str) -> bool | None:
    """Whether ``version`` is in ``spec``; None when either cannot be interpreted.

    Git URLs, file paths, tags such as ``latest`` and workspace links all give
    None: they are valid dependencies, just not ones a version can be tested on.
    """
    parsed = parse_version(version)
    if parsed is None:
        return None
    try:
        return any(_set_matches(_parse_set(part), parsed) for part in spec.split("||"))
    except InvalidRange:
        return None
