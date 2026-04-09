"""
Application configuration.

Design: Centralize Ollama URL, model names, and GitHub limits so demos can tune
behavior without touching agent logic.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CODEMEDIC_", env_file=".env", extra="ignore")

    app_version: str = "1.0.0"

    # Ollama defaults match common local install; override via env.
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3"
    ollama_fallback_model: str = "mistral"
    # Per /api/generate call; pipeline runs several calls — keep default moderate so the UI does not hang for many minutes.
    ollama_timeout_sec: int = 45
    # Health check for /api/tags (separate from generate); higher = fewer false "offline" results.
    ollama_tags_timeout_sec: float = 8.0
    ollama_tags_retries: int = 3

    # GitHub: cap files per repo for responsive demos (public API rate limits).
    github_max_files: int = 12
    github_request_timeout_sec: int = 30


settings = Settings()
