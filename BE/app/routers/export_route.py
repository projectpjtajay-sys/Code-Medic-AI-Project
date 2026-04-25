"""SARIF and other exports."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.analysis import SarifExportRequest
from app.services.sarif_builder import build_sarif_from_code_response, build_sarif_from_github_response

router = APIRouter(prefix="/export", tags=["export"])


@router.post("/sarif")
def export_sarif(body: SarifExportRequest) -> dict:
    if body.source == "code":
        if body.code_payload is None:
            raise HTTPException(status_code=400, detail="code_payload is required when source=code")
        return build_sarif_from_code_response(
            body.code_payload,
            artifact_uri=(body.artifact_uri or "snippet").strip() or "snippet",
        )
    if body.github_payload is None:
        raise HTTPException(status_code=400, detail="github_payload is required when source=github")
    return build_sarif_from_github_response(body.github_payload)
