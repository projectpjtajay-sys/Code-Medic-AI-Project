"""
Application configuration.

Design: Centralize Ollama URL, model names, and GitHub limits so demos can tune
behavior without touching agent logic.
"""

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CODEMEDIC_", env_file=".env", extra="ignore")

    app_version: str = "1.0.0"

    # Ollama defaults match common local install; override via env.
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3"
    ollama_fallback_model: str = "mistral"
    # Per /api/generate call; pipeline may run multiple calls when LLM is fully engaged.
    ollama_timeout_sec: int = 45
    # Master switch: False = rule-based bugs, deterministic fixes, template explanations (fast).
    use_llm: bool = True
    # If > 0, skip all LLM for inputs larger than this (rules-only; avoids huge prompts / multi-minute runs).
    llm_max_code_lines: int = 1200
    # If > 0, skip LLM when len(code) exceeds this (in addition to line cap).
    llm_max_code_chars: int = 0
    # When True and static rules already report bugs, skip LLM bug/fix/explain for that request (typ. sub-second vs ~90s).
    skip_llm_when_rules_find_bugs: bool = True
    # When False (default), if rules report no bugs, skip the extra LLM bug scan (clean files stay fast). Set True for a
    # slower "LLM second opinion" on rule-clean code.
    llm_supplement_if_rules_clean: bool = False
    # Parallel GitHub file analysis (each file resets LLM skip state per thread). 1 = legacy serial order.
    github_analysis_workers: int = 4
    # Health check for /api/tags (separate from generate); higher = fewer false "offline" results.
    ollama_tags_timeout_sec: float = 8.0
    ollama_tags_retries: int = 3

    # GitHub: cap files per repo for responsive demos (public API rate limits).
    github_max_files: int = 12
    github_request_timeout_sec: int = 30

    @field_validator("github_analysis_workers")
    @classmethod
    def _clamp_github_workers(cls, v: int) -> int:
        return max(1, min(32, int(v)))


settings = Settings()
