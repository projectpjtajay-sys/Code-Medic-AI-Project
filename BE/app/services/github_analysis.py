"""
Shared GitHub multi-file analysis (sync + background jobs).
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from app.config import settings
from app.schemas.analysis import AnalyzeGitHubResponse, GitHubFileResult
from app.services import github_service
from app.services.pipeline import ollama_reachable, run_analysis_for_file

logger = logging.getLogger(__name__)


def analyze_github_repo(
    owner: str,
    repo: str,
    *,
    branch: str | None = None,
    path_prefix: str | None = None,
    include_globs: list[str] | None = None,
    min_severity: str | None = None,
) -> tuple[AnalyzeGitHubResponse, list[str]]:
    """
    Returns (response, errors). Does not persist history (caller does).
    """
    errors: list[str] = []
    files_raw = github_service.fetch_repo_files(
        owner,
        repo,
        branch,
        path_prefix=path_prefix,
        include_globs=include_globs,
    )

    if not files_raw:
        errors.append(
            "No matching source files found (or filters excluded everything). "
            "Supported: .py, .js, .java, .c/.cpp/.h, .html, .ts/.tsx/.jsx. Try path prefix / globs."
        )

    ollama_available = ollama_reachable()

    def _one_file(f: dict) -> tuple[str, GitHubFileResult | None, str | None]:
        path = f["path"]
        content = f["content"]
        try:
            structure, bugs, original, fixed, explanation, llm_used = run_analysis_for_file(
                content,
                path,
                ollama_available=ollama_available,
                min_severity=min_severity,
            )
            return (
                path,
                GitHubFileResult(
                    path=path,
                    structure=structure,
                    bugs=bugs,
                    original_code=original,
                    fixed_code=fixed,
                    explanation=explanation,
                    llm_used=llm_used,
                ),
                None,
            )
        except Exception as e:
            return path, None, str(e)

    results_by_path: dict[str, GitHubFileResult] = {}
    workers = max(1, settings.github_analysis_workers)
    if workers == 1 or len(files_raw) <= 1:
        for f in files_raw:
            path, res, err = _one_file(f)
            if err:
                errors.append(f"{path}: {err}")
            elif res:
                results_by_path[path] = res
    else:
        w = min(workers, len(files_raw))
        with ThreadPoolExecutor(max_workers=w) as pool:
            futures = [pool.submit(_one_file, f) for f in files_raw]
            for fut in as_completed(futures):
                path, res, err = fut.result()
                if err:
                    errors.append(f"{path}: {err}")
                elif res:
                    results_by_path[path] = res

    results = [results_by_path[f["path"]] for f in files_raw if f["path"] in results_by_path]

    meta: dict = {"file_count": len(results)}
    if path_prefix:
        meta["path_prefix"] = path_prefix
    if include_globs:
        meta["include_globs"] = include_globs

    out = AnalyzeGitHubResponse(
        owner=owner,
        repo=repo,
        files=results,
        errors=errors,
        meta=meta,
        ollama_available=ollama_available,
    )
    return out, errors
