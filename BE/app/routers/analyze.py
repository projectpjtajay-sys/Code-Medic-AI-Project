"""
HTTP layer for analysis.

Routes:
- POST /analyze/code
- POST /analyze/github
- POST /analyze/github/async
- POST /analyze/diff
"""

from __future__ import annotations

import asyncio
import logging
from functools import partial

from fastapi import APIRouter, HTTPException

from app.schemas.analysis import (
    AnalyzeCodeRequest,
    AnalyzeCodeResponse,
    AnalyzeDiffRequest,
    AnalyzeDiffResponse,
    AnalyzeGitHubRequest,
    AnalyzeGitHubResponse,
    GitHubAsyncJobResponse,
)
from app.services import github_analysis, github_service, history_store, job_store
from app.services.pipeline import run_analysis, run_diff_analysis

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analyze", tags=["analyze"])


@router.post("/code", response_model=AnalyzeCodeResponse)
async def analyze_code(body: AnalyzeCodeRequest) -> AnalyzeCodeResponse:
    try:
        fn = partial(
            run_analysis,
            body.code,
            body.language,
            min_severity=body.min_severity,
        )
        resp = await asyncio.to_thread(fn)
    except Exception as e:
        logger.exception("analyze_code failed")
        raise HTTPException(status_code=500, detail=str(e)) from e
    try:
        await asyncio.to_thread(history_store.append_code_analysis, body.code, resp)
    except Exception as e:
        logger.warning("Could not persist analysis history: %s", e)
    return resp


@router.post("/github", response_model=AnalyzeGitHubResponse)
async def analyze_github(body: AnalyzeGitHubRequest) -> AnalyzeGitHubResponse:
    try:
        owner, repo = github_service.parse_github_repo(body.repo_url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    try:
        fn = partial(
            github_analysis.analyze_github_repo,
            owner,
            repo,
            branch=body.branch,
            path_prefix=body.path_prefix,
            include_globs=body.include_globs,
            min_severity=body.min_severity,
        )
        out, _errors = await asyncio.to_thread(fn)
    except Exception as e:
        logger.exception("GitHub analyze failed")
        raise HTTPException(status_code=502, detail=str(e)) from e

    if out.files:
        try:
            await asyncio.to_thread(history_store.append_github_analysis, out)
        except Exception as e:
            logger.warning("Could not persist GitHub analysis history: %s", e)
    return out


@router.post("/github/async", response_model=GitHubAsyncJobResponse)
async def analyze_github_async(body: AnalyzeGitHubRequest) -> GitHubAsyncJobResponse:
    try:
        owner, repo = github_service.parse_github_repo(body.repo_url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    job_id = job_store.start_github_job(
        owner,
        repo,
        branch=body.branch,
        path_prefix=body.path_prefix,
        include_globs=body.include_globs,
        min_severity=body.min_severity,
    )
    return GitHubAsyncJobResponse(job_id=job_id, poll_url=f"/jobs/{job_id}")


@router.post("/diff", response_model=AnalyzeDiffResponse)
async def analyze_diff(body: AnalyzeDiffRequest) -> AnalyzeDiffResponse:
    try:
        fn = partial(
            run_diff_analysis,
            body.base_code,
            body.head_code,
            body.language,
            min_severity=body.min_severity,
        )
        return await asyncio.to_thread(fn)
    except Exception as e:
        logger.exception("analyze_diff failed")
        raise HTTPException(status_code=500, detail=str(e)) from e
