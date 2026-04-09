"""Assemble `/system/status` payload (Ollama, GitHub limits, history counts)."""

from __future__ import annotations

import sys

import requests

from app.config import settings
from app.schemas.system_status import (
    GitHubIntegrationBlock,
    HistoryStorageBlock,
    OllamaStatusBlock,
    SystemStatusResponse,
)
from app.services import history_store
from app.services.llm_service import list_installed_ollama_models, resolved_model_tag_for_config
from app.services.pipeline import ollama_reachable


def build_system_status(*, app_version: str = "1.0.0") -> SystemStatusResponse:
    tags_ok = False
    err_hint: str | None = None
    installed: list[str] = []
    try:
        base = settings.ollama_base_url.rstrip("/")
        r = requests.get(
            base + "/api/tags",
            timeout=float(settings.ollama_tags_timeout_sec),
        )
        tags_ok = r.ok
        if r.ok:
            data = r.json() or {}
            installed = [
                str(m.get("name", "")).strip()
                for m in (data.get("models") or [])
                if m.get("name")
            ]
        elif r.status_code:
            err_hint = f"HTTP {r.status_code} from Ollama /api/tags"
    except Exception as e:
        err_hint = f"Cannot reach Ollama at {settings.ollama_base_url!r}: {e}"

    reachable = ollama_reachable()
    resolved = resolved_model_tag_for_config(settings.ollama_model)
    if not installed:
        installed = list_installed_ollama_models()

    ollama_block = OllamaStatusBlock(
        configured_base_url=settings.ollama_base_url,
        reachable=reachable,
        configured_primary_model=settings.ollama_model,
        configured_fallback_model=settings.ollama_fallback_model,
        installed_models=sorted(installed),
        resolved_primary_tag=resolved,
        tags_http_ok=tags_ok,
        error_hint=err_hint,
    )

    hist_count = history_store.count_entries()

    return SystemStatusResponse(
        app_version=app_version,
        python_version=sys.version.split()[0],
        ollama=ollama_block,
        github=GitHubIntegrationBlock(
            max_files_per_repo=settings.github_max_files,
            request_timeout_sec=settings.github_request_timeout_sec,
        ),
        history=HistoryStorageBlock(
            entry_count=hist_count,
            max_entries=200,
            storage_file=history_store.storage_filename(),
        ),
        llm_generate_timeout_sec=settings.ollama_timeout_sec,
        ollama_tags_timeout_sec=float(settings.ollama_tags_timeout_sec),
    )
