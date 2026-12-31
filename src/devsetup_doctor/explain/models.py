from __future__ import annotations

import re
from dataclasses import dataclass, field

from devsetup_doctor.core.models import Confidence

# (title, command). Either may use {placeholders} from the pattern's groups.
Step = tuple[str, str | None]


@dataclass(frozen=True)
class Rule:
    """A known error.

    Named groups end up inside commands people copy, so they must only match
    characters that are safe in a shell. ``tests/unit/test_explain.py`` checks it.
    """

    id: str
    title: str
    patterns: tuple[str, ...]
    meaning: str
    likely_cause: str
    why: str
    verify: tuple[Step, ...]
    next_steps: tuple[Step, ...]
    confidence: Confidence = Confidence.PROBABLE
    docs_url: str | None = None
    defaults: dict[str, str] = field(default_factory=dict)
    # More specific rules hide the general ones they overlap with.
    supersedes: tuple[str, ...] = ()

    def search(self, text: str) -> re.Match[str] | None:
        for pattern in self.patterns:
            match = re.search(pattern, text, re.MULTILINE)
            if match:
                return match
        return None
