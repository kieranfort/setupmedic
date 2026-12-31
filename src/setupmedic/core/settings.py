from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from platformdirs import user_data_path
from pydantic import BaseModel, ConfigDict, Field


class Settings(BaseModel):
    """User preferences. Defaults are the private, offline choice."""

    model_config = ConfigDict(extra="forbid")

    theme: Literal["system", "light", "dark"] = "system"
    scan_on_launch: bool = False
    show_passed: bool = True
    disabled_checks: list[str] = Field(default_factory=list, max_length=200)
    command_timeout: float = Field(default=8.0, ge=2, le=60)
    network_checks: bool = False
    redact_reports: bool = True
    history_enabled: bool = True
    history_retention_days: int = Field(default=90, ge=0, le=3650)  # 0 keeps everything.
    single_key_shortcuts: bool = True
    onboarding_complete: bool = False


def data_dir() -> Path:
    """Where history, settings and backups live. Overridable for tests."""
    override = os.environ.get("SETUPMEDIC_DATA_DIR")
    path = Path(override) if override else user_data_path("setupmedic", appauthor=False)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path
