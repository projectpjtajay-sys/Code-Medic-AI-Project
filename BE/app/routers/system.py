"""System status (Ollama-powered diagnostics)."""

from __future__ import annotations

from fastapi import APIRouter

from app.config import settings
from app.schemas.system_status import SystemStatusResponse
from app.services.system_status_service import build_system_status

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/status", response_model=SystemStatusResponse)
def system_status() -> SystemStatusResponse:
    return build_system_status(app_version=settings.app_version)
