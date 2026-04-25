"""User-facing preferences persisted server-side (optional; FE also mirrors to localStorage)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


LanguageHint = Literal[
    "auto",
    "python",
    "javascript",
    "java",
    "c",
    "cpp",
    "html",
    "react",
    "angular",
]


class UserPreferences(BaseModel):
    default_language_hint: LanguageHint = "auto"
    show_toast_on_analysis_complete: bool = True
    default_repo_url: str = Field(
        default="https://github.com/psf/requests",
        description="Prefill for the repository field on the dashboard",
    )


class UserPreferencesUpdate(BaseModel):
    default_language_hint: LanguageHint | None = None
    show_toast_on_analysis_complete: bool | None = None
    default_repo_url: str | None = Field(None, max_length=2048)
