"""Published end-of-life dates, bundled so the check works offline.

Sources: https://devguide.python.org/versions/ and
https://github.com/nodejs/release#release-schedule. Versions missing from these
tables are reported as unknown rather than guessed.
"""

from __future__ import annotations

from datetime import date

PYTHON_EOL = {
    "3.7": date(2023, 6, 27),
    "3.8": date(2024, 10, 7),
    "3.9": date(2025, 10, 31),
    "3.10": date(2026, 10, 31),
    "3.11": date(2027, 10, 31),
    "3.12": date(2028, 10, 31),
    "3.13": date(2029, 10, 31),
    "3.14": date(2030, 10, 31),
    "3.15": date(2031, 10, 31),
}
NODE_EOL = {
    "16": date(2023, 9, 11),
    "17": date(2022, 6, 1),
    "18": date(2025, 4, 30),
    "19": date(2023, 6, 1),
    "20": date(2026, 4, 30),
    "21": date(2024, 6, 1),
    "22": date(2027, 4, 30),
    "23": date(2025, 6, 1),
    "24": date(2028, 4, 30),
    "25": date(2026, 6, 1),
    "26": date(2029, 4, 30),
}


def python_eol(version: str) -> date | None:
    return PYTHON_EOL.get(".".join(version.split(".")[:2]))


def node_eol(version: str) -> date | None:
    return NODE_EOL.get(version.split(".")[0])
