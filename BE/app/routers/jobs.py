"""Poll async GitHub analysis jobs."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.analysis import JobStatusResponse
from app.services import job_store

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobStatusResponse)
def get_job(job_id: str) -> JobStatusResponse:
    j = job_store.get_job(job_id)
    if j is None:
        raise HTTPException(status_code=404, detail="Unknown job_id")
    return j
