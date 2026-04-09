"""
HTTP layer for analysis.

Routes:
- POST /analyze/code
- POST /analyze/github

These map 1:1 to the teacher demo script (Swagger → JSON → Angular cards).
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, HTTPException

from app.schemas.analysis import (
    AnalyzeCodeRequest,
    AnalyzeCodeResponse,
    AnalyzeGitHubRequest,
    AnalyzeGitHubResponse,
    GitHubFileResult,
)
from app.services import github_service, history_store, llm_service
from app.services.pipeline import ollama_reachable, run_analysis, run_analysis_for_file

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/analyze", tags=["analyze"])


@router.post("/code", response_model=AnalyzeCodeResponse)
async def analyze_code(body: AnalyzeCodeRequest) -> AnalyzeCodeResponse:
    try:
        # run_analysis is synchronous (requests + CPU); offload so the event loop stays responsive.
        resp = await asyncio.to_thread(run_analysis, body.code, body.language)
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

    errors: list[str] = []
    try:
        files_raw = github_service.fetch_repo_files(owner, repo)
    except Exception as e:
        logger.exception("GitHub fetch failed")
        raise HTTPException(status_code=502, detail=f"GitHub API error: {e}") from e

    if not files_raw:
        errors.append("No .py/.js files found (or API empty). Try a public repo with source files.")

    ollama_available = ollama_reachable()
    use_llm = ollama_available
    llm_service.reset_llm_session()

    results: list[GitHubFileResult] = []
    for f in files_raw:
        path = f["path"]
        content = f["content"]
        try:
            structure, bugs, original, fixed, explanation, llm_used = run_analysis_for_file(
                content, path, use_llm=use_llm
            )
            results.append(
                GitHubFileResult(
                    path=path,
                    structure=structure,
                    bugs=bugs,
                    original_code=original,
                    fixed_code=fixed,
                    explanation=explanation,
                    llm_used=llm_used,
                )
            )
        except Exception as e:
            errors.append(f"{path}: {e}")

    out = AnalyzeGitHubResponse(
        owner=owner,
        repo=repo,
        files=results,
        errors=errors,
        meta={"file_count": len(results)},
        ollama_available=ollama_available,
    )
    if results:
        try:
            await asyncio.to_thread(history_store.append_github_analysis, out)
        except Exception as e:
            logger.warning("Could not persist GitHub analysis history: %s", e)
    return out
