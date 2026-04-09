"""Rich system / Ollama status for the System Status page."""

from __future__ import annotations

from pydantic import BaseModel, Field


class OllamaStatusBlock(BaseModel):
    configured_base_url: str
    reachable: bool
    configured_primary_model: str
    configured_fallback_model: str
    installed_models: list[str] = Field(default_factory=list)
    resolved_primary_tag: str | None = Field(
        None, description="Installed tag matching primary model family, if any"
    )
    tags_http_ok: bool = False
    error_hint: str | None = None


class GitHubIntegrationBlock(BaseModel):
    max_files_per_repo: int
    request_timeout_sec: int


class HistoryStorageBlock(BaseModel):
    entry_count: int
    max_entries: int
    storage_file: str


class SystemStatusResponse(BaseModel):
    app_name: str = "CodeMedic AI"
    app_version: str
    python_version: str
    ollama: OllamaStatusBlock
    github: GitHubIntegrationBlock
    history: HistoryStorageBlock
    llm_generate_timeout_sec: int
    ollama_tags_timeout_sec: float
