"""
GitHub API: fetch repository tree and file contents for .py / .js files.

Public repos work without a token; unauthenticated rate limit is low — we cap
file count in settings for stable demos.
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

import requests

from app.config import settings

logger = logging.getLogger(__name__)

GITHUB_API = "https://api.github.com"


def parse_github_repo(url: str) -> tuple[str, str]:
    """
    Accept https://github.com/owner/repo or owner/repo; return (owner, repo).
    """
    u = url.strip().rstrip("/")
    if "github.com" not in u and "/" in u and u.count("/") == 1:
        owner, repo = u.split("/", 1)
        return owner, repo.replace(".git", "")
    parsed = urlparse(u if "://" in u else "https://" + u)
    path = parsed.path.strip("/")
    parts = [p for p in path.split("/") if p]
    if len(parts) < 2:
        raise ValueError("Invalid GitHub URL: need owner/repo")
    owner, repo = parts[0], parts[1].replace(".git", "")
    return owner, repo


def _get_json(url: str, headers: dict[str, str] | None = None) -> Any:
    h = {"Accept": "application/vnd.github+json", "User-Agent": "CodeMedic-AI-Demo"}
    if headers:
        h.update(headers)
    r = requests.get(url, headers=h, timeout=settings.github_request_timeout_sec)
    r.raise_for_status()
    return r.json()


def fetch_repo_files(owner: str, repo: str, branch: str | None = None) -> list[dict[str, str]]:
    """
    Return list of {path, content} for text .py/.js files (truncated list for demo).
    """
    ref = branch
    if not ref:
        repo_url = f"{GITHUB_API}/repos/{owner}/{repo}"
        try:
            info = _get_json(repo_url)
            ref = info.get("default_branch") or "main"
        except Exception as e:
            logger.warning("Could not resolve default branch: %s", e)
            ref = "main"

    tree_url = f"{GITHUB_API}/repos/{owner}/{repo}/git/trees/{ref}?recursive=1"
    tree_data = _get_json(tree_url)
    if not tree_data.get("tree"):
        return []

    paths: list[str] = []
    for item in tree_data["tree"]:
        if item.get("type") != "blob":
            continue
        p = item.get("path") or ""
        if p.endswith(".py") or p.endswith(".js") or p.endswith(".mjs") or p.endswith(".cjs"):
            if any(skip in p for skip in ("/node_modules/", "/dist/", "/build/", "/vendor/")):
                continue
            paths.append(p)

    paths.sort()
    paths = paths[: settings.github_max_files]

    results: list[dict[str, str]] = []
    for p in paths:
        content_url = f"{GITHUB_API}/repos/{owner}/{repo}/contents/{p}?ref={ref}"
        try:
            blob = _get_json(content_url)
            if blob.get("type") != "file" or blob.get("encoding") != "base64":
                continue
            import base64

            b64 = blob["content"].replace("\n", "").replace("\r", "")
            raw = base64.b64decode(b64).decode("utf-8", errors="replace")
            # Skip huge files
            if len(raw) > 80_000:
                raw = raw[:80_000] + "\n# ... truncated for demo ...\n"
            results.append({"path": p, "content": raw})
        except Exception as e:
            logger.warning("Skip file %s: %s", p, e)
    return results
