"""
Ollama LLM integration (free, local).

Uses POST /api/generate as specified. If Ollama is down, callers should fall back
to rule-based agents (see bug_detector_agent, etc.).
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import requests

from app.config import settings

logger = logging.getLogger(__name__)

_tls = threading.local()


def _skip_remaining_get() -> bool:
    return bool(getattr(_tls, "skip_remaining_llm_calls", False))


def _skip_remaining_set(val: bool) -> None:
    _tls.skip_remaining_llm_calls = val


# After one read-timeout, skip further Ollama calls for this logical analysis (bug → fix → explain).
# Thread-local so parallel GitHub file workers do not clobber each other.

# Cache tag list so we do not hit /api/tags on every agent call; TTL keeps renames in sync.
_tag_cache_names: list[str] | None = None
_tag_cache_at: float = 0.0
_TAG_TTL_SEC = 45.0


def _ollama_url() -> str:
    return settings.ollama_base_url.rstrip("/") + "/api/generate"


def list_installed_ollama_models() -> list[str]:
    """Public: names from last successful /api/tags refresh (may be empty if Ollama is down)."""
    return list(_installed_model_names())


def _installed_model_names() -> list[str]:
    """Full names from Ollama /api/tags (e.g. llama3.2:latest)."""
    global _tag_cache_names, _tag_cache_at
    now = time.monotonic()
    if _tag_cache_names is not None and (now - _tag_cache_at) < _TAG_TTL_SEC:
        return _tag_cache_names
    try:
        base = settings.ollama_base_url.rstrip("/")
        r = requests.get(base + "/api/tags", timeout=float(settings.ollama_tags_timeout_sec))
        if not r.ok:
            return _tag_cache_names or []
        data = r.json() or {}
        names = [str(m.get("name", "")).strip() for m in (data.get("models") or []) if m.get("name")]
        _tag_cache_names = names
        _tag_cache_at = now
        return names
    except Exception as e:
        logger.debug("Could not list Ollama models: %s", e)
        return _tag_cache_names or []


def resolved_model_tag_for_config(configured: str) -> str | None:
    """Map CODEMEDIC_OLLAMA_MODEL short name to an installed tag, if any."""
    if not configured or not configured.strip():
        return None
    return _resolved_model_tag(configured.strip(), _installed_model_names())


def _resolved_model_tag(configured: str, installed: list[str]) -> str | None:
    """
    Map config 'llama3' to an installed tag like 'llama3.2:latest' so /api/generate does not 404.
    """
    if not configured or not configured.strip():
        return None
    want_stem = configured.split(":")[0].strip().lower()
    for raw in installed:
        stem = raw.split(":")[0].lower()
        if stem == want_stem or stem.startswith(want_stem + "."):
            return raw
    return None


def _model_candidates(configured: str, installed: list[str]) -> list[str]:
    """
    Names to try with /api/generate.

    If we resolved an installed tag (e.g. llama3.2:3b), use ONLY that — do not also try
    'llama3', which is not a valid Ollama tag and produces noisy 404s.
    """
    c = configured.strip()
    if not c:
        return []
    if installed:
        resolved = _resolved_model_tag(c, installed)
        if resolved:
            return [resolved]
    return [c]


def reset_llm_session() -> None:
    """Call at the start of each /analyze/code or batch so timeout circuit does not leak."""
    global _skip_remaining_llm_calls
    _skip_remaining_llm_calls = False


def _call_ollama(model: str, prompt: str) -> str | None:
    if _skip_remaining_get():
        return None

    payload: dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "stream": False,
    }
    try:
        r = requests.post(
            _ollama_url(),
            json=payload,
            timeout=settings.ollama_timeout_sec,
        )
        r.raise_for_status()
        data = r.json()
        return (data.get("response") or "").strip()
    except requests.exceptions.Timeout:
        logger.warning(
            "Ollama timed out for model %s (%ss). Skipping remaining LLM calls for this request.",
            model,
            settings.ollama_timeout_sec,
        )
        _skip_remaining_set(True)
        return None
    except requests.exceptions.HTTPError as e:
        code = e.response.status_code if e.response is not None else 0
        if code == 404:
            logger.debug("Ollama /api/generate: model not found (%s)", model)
        else:
            logger.warning("Ollama HTTP error for model %s: %s", model, e)
        return None
    except Exception as e:
        logger.warning("Ollama call failed for model %s: %s", model, e)
        return None


def _generate_with_fallback(prompt: str) -> tuple[str | None, str | None]:
    """
    Try primary model, then fallback. Uses exact tags from /api/generate when the short
    name (e.g. llama3) does not match what is installed (e.g. llama3.2:latest).
    """
    if _skip_remaining_get():
        return None, None

    installed = _installed_model_names()
    for cfg in (settings.ollama_model, settings.ollama_fallback_model):
        if not cfg:
            continue
        candidates = _model_candidates(cfg, installed) if installed else [cfg.strip()]
        for model in candidates:
            if not model:
                continue
            out = _call_ollama(model, prompt)
            if out:
                return out, model
    return None, None


def generate_bug_analysis(code: str) -> tuple[str | None, str | None]:
    """
    Bug Detector Agent — LLM path.

    Prompt engineering (per spec): ask for line numbers to align with UI.
    """
    prompt = (
        "Analyze the following code. Identify bugs with line numbers.\n"
        "List each issue on its own line as: Line N: [category] description\n"
        "Categories: syntax, logic, smell, security.\n"
        "If no bugs, say: No issues found.\n\n"
        f"```\n{code}\n```"
    )
    return _generate_with_fallback(prompt)


def generate_fix(code: str) -> tuple[str | None, str | None]:
    """Fix Generator Agent — LLM path."""
    prompt = (
        "Fix the following buggy code. Return corrected version.\n"
        "Output ONLY the full corrected source code inside a single fenced block:\n"
        "```\n...\n```\n\n"
        f"Original code:\n```\n{code}\n```"
    )
    return _generate_with_fallback(prompt)


def generate_explanation(code: str, fix: str) -> tuple[str | None, str | None]:
    """Explanation Agent — LLM path."""
    prompt = (
        "Explain the bug and fix in simple terms.\n"
        "Use short sections: What is wrong, Why it is wrong, How the fix works.\n"
        "Keep it beginner-friendly.\n\n"
        f"BEFORE:\n```\n{code}\n```\n\nAFTER:\n```\n{fix}\n```"
    )
    return _generate_with_fallback(prompt)


def extract_fenced_code(text: str) -> str | None:
    """Pull first ``` ... ``` block from model output (for fixed code)."""
    if "```" not in text:
        return None
    parts = text.split("```")
    if len(parts) < 2:
        return None
    block = parts[1]
    if block.lstrip().startswith("\n"):
        block = block.lstrip()[1:]
    # strip optional language tag on first line
    lines = block.splitlines()
    if lines and lines[0].strip().isalpha():
        lines = lines[1:]
    return "\n".join(lines).strip() or None


def parse_bug_lines(llm_text: str) -> list[dict[str, Any]]:
    """Best-effort parse of 'Line N: [cat] desc' into structured dicts."""
    bugs: list[dict[str, Any]] = []
    for raw in llm_text.splitlines():
        line = raw.strip()
        if not line or "no issues" in line.lower():
            continue
        if not line.lower().startswith("line "):
            continue
        try:
            rest = line.split(":", 2)
            if len(rest) < 2:
                continue
            num_part = rest[0].replace("Line", "").strip()
            line_no = int(num_part)
            tail = rest[1].strip()
            if len(rest) == 3:
                tail = rest[1].strip() + ":" + rest[2].strip()
            category = "llm"
            desc = tail
            if tail.startswith("[") and "]" in tail:
                end = tail.index("]")
                category = tail[1:end].strip().lower() or "llm"
                desc = tail[end + 1 :].strip()
            bugs.append(
                {
                    "line": line_no,
                    "description": desc,
                    "category": category if category in {"syntax", "logic", "smell", "security"} else "llm",
                    "severity": "medium",
                }
            )
        except ValueError:
            continue
    return bugs
