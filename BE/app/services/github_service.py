"""
GitHub API: fetch repository tree and file contents for supported text sources.

Public repos work without a token; unauthenticated rate limit is low — we cap
file count in settings for stable demos.
"""

from __future__ import annotations

import fnmatch
import logging
from typing import Any
from urllib.parse import urlparse

import requests

from app.config import settings

logger = logging.getLogger(__name__)

GITHUB_API = "https://api.github.com"

_ANALYZABLE_SUFFIXES = (
    ".py",
    ".js",
    ".mjs",
    ".cjs",
    ".java",
    ".c",
    ".cpp",
    ".cc",
    ".cxx",
    ".h",
    ".hpp",
    ".hh",
    ".html",
    ".htm",
    ".tsx",
    ".jsx",
    ".ts",
)


def _is_analyzable_path(path: str) -> bool:
    p = path.lower()
    return any(p.endswith(s) for s in _ANALYZABLE_SUFFIXES)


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


def fetch_repo_files(
    owner: str,
    repo: str,
    branch: str | None = None,
    *,
    path_prefix: str | None = None,
    include_globs: list[str] | None = None,
) -> list[dict[str, str]]:
    """
    Return list of {path, content} for supported extensions (truncated list for demo).

    ``path_prefix`` — only paths starting with this string (normalized with trailing slash).
    ``include_globs`` — if set, path must match at least one fnmatch pattern (e.g. ``src/**/*.py``).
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

    prefix_norm = path_prefix.strip().replace("\\", "/") if path_prefix else None
    if prefix_norm and not prefix_norm.endswith("/"):
        prefix_norm = prefix_norm + "/"

    globs = [g.strip() for g in (include_globs or []) if g and g.strip()]

    paths: list[str] = []
    for item in tree_data["tree"]:
        if item.get("type") != "blob":
            continue
        p = item.get("path") or ""
        if _is_analyzable_path(p):
            if any(skip in p for skip in ("/node_modules/", "/dist/", "/build/", "/vendor/")):
                continue
            if prefix_norm and not p.startswith(prefix_norm):
                continue
            if globs and not any(fnmatch.fnmatch(p, pat) for pat in globs):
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
