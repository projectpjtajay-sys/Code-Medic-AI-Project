"""Non-secret server configuration exposed to the Settings UI."""

from __future__ import annotations

from pydantic import BaseModel


class ServerPublicConfig(BaseModel):
    ollama_base_url: str
    ollama_model: str
    ollama_fallback_model: str
    ollama_timeout_sec: int
    use_llm: bool
    llm_max_code_lines: int
    llm_max_code_chars: int
    skip_llm_when_rules_find_bugs: bool
    llm_supplement_if_rules_clean: bool
    github_analysis_workers: int
    github_max_files: int
    github_request_timeout_sec: int
