"""Removes personal and secret values from anything that leaves the app."""

from __future__ import annotations

import getpass
import os
import re
from typing import Any

from devsetup_doctor.core.environment import Environment

_SECRETS = (
    # Known token formats.
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bnpm_[A-Za-z0-9]{30,}"),
    re.compile(r"\bpypi-[A-Za-z0-9_-]{30,}"),
    re.compile(r"\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    re.compile(r"\bAIza[A-Za-z0-9_-]{30,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"),
    re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S
    ),
)
_URL_CREDENTIALS = re.compile(r"(\b[a-z][a-z0-9+.-]*://)[^/\s@]+@", re.I)
_BEARER = re.compile(r"\b(bearer|basic)\s+[A-Za-z0-9+/._=-]{8,}", re.I)
_ASSIGNMENT = re.compile(
    r"((?:[\w-]*(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|credentials?))"
    r"[\"']?\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;&]+)",
    re.I,
)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_OTHER_HOMES = re.compile(r"((?:/Users|/home|[A-Za-z]:\\Users)[/\\])([^/\\\s:\"']+)")

SECRET = "[redacted]"  # noqa: S105 - the replacement text itself


class Redactor:
    def __init__(self, home: str, username: str | None, project: str | None = None) -> None:
        self._paths: list[tuple[str, str]] = []
        for path, label in ((project, "<project>"), (home, "~")):
            if path:
                variants = {path, os.path.realpath(path)}
                self._paths += [(v, label) for v in sorted(variants, key=len, reverse=True)]
        # A short or generic name would mangle ordinary words.
        generic = {"root", "user", "admin", "home", "test", "runner"}
        self._user = (
            re.compile(rf"(?<![A-Za-z0-9]){re.escape(username)}(?![A-Za-z0-9])", re.I)
            if username and len(username) > 2 and username.lower() not in generic
            else None
        )

    @classmethod
    def for_environment(cls, env: Environment, project: str | None = None) -> Redactor:
        try:
            username: str | None = getpass.getuser()
        except (OSError, KeyError, ImportError):
            username = env.home.name
        return cls(str(env.home), username, project)

    def text(self, value: str) -> str:
        for pattern in _SECRETS:
            value = pattern.sub(SECRET, value)
        value = _URL_CREDENTIALS.sub(r"\1", value)
        value = _BEARER.sub(rf"\1 {SECRET}", value)
        value = _ASSIGNMENT.sub(rf"\1{SECRET}", value)
        for path, label in self._paths:
            value = re.sub(rf"{re.escape(path)}(?![\w.-])", label, value)
        value = _OTHER_HOMES.sub(r"\1<user>", value)
        value = _EMAIL.sub("<email>", value)
        return self._user.sub("<user>", value) if self._user else value

    def data(self, value: Any) -> Any:
        """Redact every string in a JSON-like structure, including keys."""
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, dict):
            return {
                self.text(k) if isinstance(k, str) else k: self.data(v) for k, v in value.items()
            }
        if isinstance(value, list | tuple):
            return [self.data(v) for v in value]
        return value
