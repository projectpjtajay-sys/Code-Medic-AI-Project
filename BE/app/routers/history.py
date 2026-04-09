"""Analysis history API (list / delete; entries are created by analyze routes)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query

from app.schemas.history import HistoryListResponse
from app.services import history_store

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_model=HistoryListResponse)
def list_history(limit: int = Query(100, ge=1, le=200)) -> HistoryListResponse:
    entries = history_store.list_entries(limit=limit)
    total = history_store.count_entries()
    return HistoryListResponse(entries=entries, total=total)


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
