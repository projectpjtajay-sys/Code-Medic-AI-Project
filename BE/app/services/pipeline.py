"""
End-to-end orchestration: Analyzer → Bug Detector → Fix Generator → Explanation.

This module is the single place that encodes multi-agent order for /analyze/code
and per-file GitHub analysis.
"""

from __future__ import annotations

import logging
import time

from app.agents import bug_detector_agent, code_analyzer_agent, explanation_agent, fix_generator_agent
from app.config import settings
from app.schemas.analysis import AnalyzeCodeResponse, AnalyzeDiffResponse, BugReport, CodeStructure
from app.services import llm_service
from app.services.diff_scope import changed_line_numbers_in_head, filter_bugs_to_diff
from app.services.postprocess_bugs import postprocess_bug_list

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


def _code_line_count(code: str) -> int:
    if not (code or "").strip():
        return 0
    return code.count("\n") + 1


def effective_llm_for_code(code: str, ollama_available: bool) -> bool:
    """
    False when LLM is disabled by config, Ollama is down, or the payload is too large for LLM prompts.
    """
    if not settings.use_llm:
        return False
    if not ollama_available:
        return False
    n = _code_line_count(code)
    if settings.llm_max_code_lines > 0 and n > settings.llm_max_code_lines:
        logger.info(
            "LLM disabled for this input: %s lines (limit %s).",
            n,
            settings.llm_max_code_lines,
        )
        return False
    if settings.llm_max_code_chars > 0 and len(code) > settings.llm_max_code_chars:
        logger.info(
            "LLM disabled for this input: %s chars (limit %s).",
            len(code),
            settings.llm_max_code_chars,
        )
        return False
    return True


def _use_llm_fix_explain(effective_llm: bool, bugs: list[BugReport], bug_llm: bool) -> bool:
    """
    When rules already found bugs and we skipped the LLM bug pass, do not call fix/explain LLM either
    (deterministic fix + template explanation — much faster).
    """
    fast_rule_only = (
        effective_llm
        and settings.skip_llm_when_rules_find_bugs
        and len(bugs) > 0
        and not bug_llm
    )
    return bool(effective_llm and len(bugs) > 0 and not fast_rule_only)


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


def run_analysis(
    code: str,
    language_hint: str | None,
    *,
    min_severity: str | None = None,
) -> AnalyzeCodeResponse:
    llm_service.reset_llm_session()
    ollama_available = ollama_reachable()
    effective_llm = effective_llm_for_code(code, ollama_available)
    if not effective_llm and ollama_available:
        logger.info("LLM skipped for this request (config, size cap, or rules-fast path will apply).")
    elif not ollama_available:
        logger.info("Ollama unavailable — using rule-based fallback.")

    structure: CodeStructure = code_analyzer_agent.analyze_code(code, language_hint)

    bugs, bug_llm, bug_model = bug_detector_agent.detect_bugs(code, structure, use_llm=effective_llm)
    bugs = postprocess_bug_list(code, bugs, min_severity)

    use_fe = _use_llm_fix_explain(effective_llm, bugs, bug_llm)
    fixed, fix_llm, fix_model = fix_generator_agent.generate_fix(code, structure, bugs, use_llm=use_fe)

    explanation, expl_llm, expl_model = explanation_agent.explain(code, fixed, bugs, use_llm=use_fe)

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
    code: str,
    path: str,
    *,
    ollama_available: bool,
    min_severity: str | None = None,
) -> tuple[CodeStructure, list[BugReport], str, str, str, bool]:
    """
    One repository file. Resets LLM session per call so parallel GitHub workers stay isolated.
    """
    llm_service.reset_llm_session()
    effective_llm = effective_llm_for_code(code, ollama_available)
    pl = path.lower()
    hint: str | None = None
    if pl.endswith(".py"):
        hint = "python"
    elif pl.endswith((".js", ".mjs", ".cjs")):
        hint = "javascript"
    elif pl.endswith(".java"):
        hint = "java"
    elif pl.endswith(".c"):
        hint = "c"
    elif pl.endswith(".c"):
        hint = "c"
    elif pl.endswith((".cpp", ".cc", ".cxx", ".hpp", ".hh", ".h")):
        hint = "cpp"
    elif pl.endswith((".html", ".htm")):
        hint = "html"
    elif pl.endswith((".tsx", ".jsx")):
        hint = "react"
    elif pl.endswith(".ts"):
        hint = "angular" if ".component." in pl or pl.endswith(".module.ts") else "react"
    structure = code_analyzer_agent.analyze_code(code, hint)
    bugs, bug_llm, _ = bug_detector_agent.detect_bugs(code, structure, use_llm=effective_llm)
    bugs = postprocess_bug_list(code, bugs, min_severity)
    use_fe = _use_llm_fix_explain(effective_llm, bugs, bug_llm)
    fixed, fix_llm, _ = fix_generator_agent.generate_fix(code, structure, bugs, use_llm=use_fe)
    explanation, expl_llm, _ = explanation_agent.explain(code, fixed, bugs, use_llm=use_fe)
    llm_used = bool(bug_llm or fix_llm or expl_llm)
    return structure, bugs, code, fixed, explanation, llm_used


def run_diff_analysis(
    base_code: str,
    head_code: str,
    language_hint: str | None,
    *,
    min_severity: str | None = None,
) -> AnalyzeDiffResponse:
    """
    Run full detection on head, then keep only findings on lines touched vs base.
    Fix/explain run on the scoped bug list.
    """
    llm_service.reset_llm_session()
    ollama_available = ollama_reachable()
    effective_llm = effective_llm_for_code(head_code, ollama_available)
    if not effective_llm and ollama_available:
        logger.info("LLM skipped for diff request (config or size cap).")
    elif not ollama_available:
        logger.info("Ollama unavailable — using rule-based fallback.")

    changed = changed_line_numbers_in_head(base_code, head_code)
    structure = code_analyzer_agent.analyze_code(head_code, language_hint)

    bugs_raw, bug_llm, bug_model = bug_detector_agent.detect_bugs(head_code, structure, use_llm=effective_llm)
    bugs_full = postprocess_bug_list(head_code, bugs_raw, min_severity)
    before_ct = len(bugs_full)
    bugs = filter_bugs_to_diff(bugs_full, changed)

    use_fe = _use_llm_fix_explain(effective_llm, bugs_full, bug_llm) and len(bugs) > 0

    fixed, fix_llm, fix_model = fix_generator_agent.generate_fix(
        head_code, structure, bugs, use_llm=use_fe
    )
    explanation, expl_llm, expl_model = explanation_agent.explain(
        head_code, fixed, bugs, use_llm=use_fe
    )

    llm_used = bool(bug_llm or fix_llm or expl_llm)
    ollama_model = fix_model or expl_model or bug_model

    return AnalyzeDiffResponse(
        structure=structure,
        bugs=bugs,
        bugs_before_diff_filter=before_ct,
        changed_lines_in_head=len(changed),
        original_code=head_code,
        fixed_code=fixed,
        explanation=explanation,
        llm_used=llm_used,
        ollama_model=ollama_model,
        ollama_available=ollama_available,
    )
