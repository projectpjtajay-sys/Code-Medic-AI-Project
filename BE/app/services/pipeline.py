"""
End-to-end orchestration: Analyzer → Bug Detector → Fix Generator → Explanation.

This module is the single place that encodes multi-agent order for /analyze/code
and per-file GitHub analysis.
"""

from __future__ import annotations

import logging
import time

from app.agents import bug_detector_agent, code_analyzer_agent, explanation_agent, fix_generator_agent
from app.schemas.analysis import AnalyzeCodeResponse, BugReport, CodeStructure
from app.services import llm_service

logger = logging.getLogger(__name__)


def _ollama_tags_json() -> dict | None:
    """GET /api/tags with retries; returns parsed JSON dict or None."""
    try:
        import requests

        from app.config import settings

        base = settings.ollama_base_url.rstrip("/")
        url = base + "/api/tags"
        retries = max(1, int(settings.ollama_tags_retries))
        for attempt in range(retries):
            try:
                r = requests.get(url, timeout=float(settings.ollama_tags_timeout_sec))
                if r.ok:
                    return r.json() or {}
            except Exception as e:
                if attempt == retries - 1:
                    logger.debug("Ollama /api/tags attempt failed: %s", e)
            if attempt + 1 < retries:
                time.sleep(0.35 * (attempt + 1))
    except Exception:
        pass
    return None


def _model_family_installed(installed_names: set[str], configured: str) -> bool:
    """
    True if an installed Ollama model matches the configured name.

    Handles tags (llama3:latest), minor versions (llama3.2 when CODEMEDIC_OLLAMA_MODEL=llama3),
    and exact stem matches (mistral ↔ mistral:latest).
    """
    if not configured or not configured.strip():
        return False
    want_stem = configured.split(":")[0].strip().lower()
    if not want_stem:
        return False
    for raw in installed_names:
        if not raw:
            continue
        stem = raw.split(":")[0].lower()
        if stem == want_stem:
            return True
        if stem.startswith(want_stem + "."):
            return True
    return False


def ollama_reachable() -> bool:
    """
    True if Ollama responds to /api/tags and a configured model family is present.

    Separate from llm_used: the LLM can still fail per-request (timeout) while this stays True.
    """
    data = _ollama_tags_json()
    if not data:
        return False
    models = data.get("models") or []
    names = {str(m.get("name", "")).strip() for m in models if m.get("name")}
    if not names:
        return False

    from app.config import settings

    return _model_family_installed(names, settings.ollama_model) or _model_family_installed(
        names, settings.ollama_fallback_model
    )


def run_analysis(code: str, language_hint: str | None) -> AnalyzeCodeResponse:
    llm_service.reset_llm_session()
    ollama_available = ollama_reachable()
    use_llm = ollama_available
    if not use_llm:
        logger.info("Ollama unavailable — using rule-based fallback.")

    structure: CodeStructure = code_analyzer_agent.analyze_code(code, language_hint)

    bugs, bug_llm, bug_model = bug_detector_agent.detect_bugs(code, structure, use_llm=use_llm)

    fixed, fix_llm, fix_model = fix_generator_agent.generate_fix(code, structure, bugs, use_llm=use_llm)

    explanation, expl_llm, expl_model = explanation_agent.explain(code, fixed, bugs, use_llm=use_llm)

    llm_used = bool(bug_llm or fix_llm or expl_llm)
    ollama_model = fix_model or expl_model or bug_model

    return AnalyzeCodeResponse(
        structure=structure,
        bugs=bugs,
        original_code=code,
        fixed_code=fixed,
        explanation=explanation,
        llm_used=llm_used,
        ollama_model=ollama_model,
        ollama_available=ollama_available,
    )


def run_analysis_for_file(
    code: str, path: str, *, use_llm: bool
) -> tuple[CodeStructure, list[BugReport], str, str, str, bool]:
    """GitHub path hints language from extension. Pass use_llm from a single ollama_reachable() in the router."""
    hint = None
    if path.endswith(".py"):
        hint = "python"
    elif path.endswith((".js", ".mjs", ".cjs")):
        hint = "javascript"
    structure = code_analyzer_agent.analyze_code(code, hint)
    bugs, bug_llm, _ = bug_detector_agent.detect_bugs(code, structure, use_llm=use_llm)
    fixed, fix_llm, _ = fix_generator_agent.generate_fix(code, structure, bugs, use_llm=use_llm)
    explanation, expl_llm, _ = explanation_agent.explain(code, fixed, bugs, use_llm=use_llm)
    llm_used = bool(bug_llm or fix_llm or expl_llm)
    return structure, bugs, code, fixed, explanation, llm_used
