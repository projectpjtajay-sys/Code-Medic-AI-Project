"""Analysis history entries persisted on the server (demo-friendly JSON store)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HistoryEntry(BaseModel):
    id: str
    created_at: str = Field(..., description="ISO-8601 UTC timestamp")
    kind: Literal["code", "github"]
    title: str
    language: str | None = None
    bug_count: int = 0
    critical_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    llm_used: bool = False
    ollama_available: bool = False
    ollama_model: str | None = None
    code_preview: str | None = Field(None, description="Truncated snippet; never full sources")
    repo_owner: str | None = None
    repo_name: str | None = None
    file_count: int | None = Field(None, description="GitHub runs: analyzed files")
    issue_summaries: list[str] = Field(default_factory=list, description="Up to first few bug lines")


class HistoryListResponse(BaseModel):
    entries: list[HistoryEntry]
    total: int = Field(..., description="Count matching current filters")
    limit: int = 100
    offset: int = 0
