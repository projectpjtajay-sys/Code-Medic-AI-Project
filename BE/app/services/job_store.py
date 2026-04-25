"""
In-process GitHub analysis jobs (poll GET /jobs/{id}).

Single-process demo: no Redis. Jobs are lost on server restart.
"""

from __future__ import annotations

import logging
import threading
import uuid
from typing import Any

from app.schemas.analysis import AnalyzeGitHubResponse, JobStatusResponse
from app.services import github_analysis, history_store

logger = logging.getLogger(__name__)

_LOCK = threading.Lock()
_JOBS: dict[str, dict[str, Any]] = {}


def _set(job_id: str, **kwargs: Any) -> None:
    with _LOCK:
        if job_id in _JOBS:
            _JOBS[job_id].update(kwargs)


def start_github_job(
    owner: str,
    repo: str,
    *,
    branch: str | None = None,
    path_prefix: str | None = None,
    include_globs: list[str] | None = None,
    min_severity: str | None = None,
) -> str:
    job_id = str(uuid.uuid4())
    with _LOCK:
        _JOBS[job_id] = {
            "status": "queued",
            "result": None,
            "error": None,
        }

    def run() -> None:
        try:
            _set(job_id, status="running")
            out, _errs = github_analysis.analyze_github_repo(
                owner,
                repo,
                branch=branch,
                path_prefix=path_prefix,
                include_globs=include_globs,
                min_severity=min_severity,
            )
            if out.files:
                try:
                    history_store.append_github_analysis(out)
                except Exception as e:
                    logger.warning("Job history append failed: %s", e)
            _set(job_id, status="completed", result=out)
        except Exception as e:
            logger.exception("GitHub job failed")
            _set(job_id, status="failed", error=str(e))

    t = threading.Thread(target=run, name=f"codemedic-job-{job_id[:8]}", daemon=True)
    t.start()
    return job_id


def get_job(job_id: str) -> JobStatusResponse | None:
    with _LOCK:
        row = _JOBS.get(job_id)
        if not row:
            return None
        st = row["status"]
        err = row.get("error")
        res = row.get("result")
        if isinstance(res, AnalyzeGitHubResponse):
            return JobStatusResponse(job_id=job_id, status=st, error=err, result=res)
        return JobStatusResponse(job_id=job_id, status=st, error=err, result=None)
