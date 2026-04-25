"""Server config (read-only) and user preferences (GET/PUT)."""

from __future__ import annotations

from fastapi import APIRouter

from app.config import settings
from app.schemas.preferences import UserPreferences, UserPreferencesUpdate
from app.schemas.server_config import ServerPublicConfig
from app.services import preferences_store

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/server", response_model=ServerPublicConfig)
def get_server_config() -> ServerPublicConfig:
    return ServerPublicConfig(
        ollama_base_url=settings.ollama_base_url,
        ollama_model=settings.ollama_model,
        ollama_fallback_model=settings.ollama_fallback_model,
        ollama_timeout_sec=settings.ollama_timeout_sec,
        use_llm=settings.use_llm,
        llm_max_code_lines=settings.llm_max_code_lines,
        llm_max_code_chars=settings.llm_max_code_chars,
        skip_llm_when_rules_find_bugs=settings.skip_llm_when_rules_find_bugs,
        llm_supplement_if_rules_clean=settings.llm_supplement_if_rules_clean,
        github_analysis_workers=settings.github_analysis_workers,
        github_max_files=settings.github_max_files,
        github_request_timeout_sec=settings.github_request_timeout_sec,
    )


@router.get("/preferences", response_model=UserPreferences)
def get_preferences() -> UserPreferences:
    return preferences_store.load_preferences()


@router.put("/preferences", response_model=UserPreferences)
def put_preferences(body: UserPreferencesUpdate) -> UserPreferences:
    return preferences_store.save_preferences(body)
