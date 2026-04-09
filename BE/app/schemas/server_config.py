"""Non-secret server configuration exposed to the Settings UI."""

from __future__ import annotations

from pydantic import BaseModel


class ServerPublicConfig(BaseModel):
    ollama_base_url: str
    ollama_model: str
    ollama_fallback_model: str
    ollama_timeout_sec: int
    github_max_files: int
    github_request_timeout_sec: int
