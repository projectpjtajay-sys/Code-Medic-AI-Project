"""Analysis history API (list / delete; entries are created by analyze routes)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query

from app.schemas.history import HistoryListResponse
from app.services import history_store

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_model=HistoryListResponse)
def list_history(
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0, le=10_000),
    kind: str | None = Query(None, description="code | github"),
    q: str | None = Query(None, description="Search title, repo, preview, id"),
) -> HistoryListResponse:
    if kind is not None and kind not in ("code", "github"):
        kind = None
    entries = history_store.list_entries(limit=limit, offset=offset, kind=kind, q=q)
    total = history_store.count_entries(kind=kind, q=q)
    return HistoryListResponse(entries=entries, total=total, limit=limit, offset=offset)


@router.delete("/{entry_id}")
def delete_history_entry(entry_id: str) -> dict:
    if not history_store.delete_entry(entry_id):
        raise HTTPException(status_code=404, detail="Entry not found")
    return {"ok": True, "id": entry_id}


@router.delete("")
def clear_history() -> dict:
    n = history_store.clear_all()
    logger.info("Cleared %s history entries", n)
    return {"ok": True, "removed": n}
