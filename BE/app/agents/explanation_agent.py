"""
Explanation Agent

Produces human-readable: what / why / how.
LLM first; fallback summarizes rule-based bugs and before/after diff hint.
"""

from __future__ import annotations

import logging

from app.schemas.analysis import BugReport
from app.services import llm_service

logger = logging.getLogger(__name__)


def _fallback_explanation(code: str, fixed: str, bugs: list[BugReport]) -> str:
    if not bugs:
        if code.strip() == fixed.strip():
            return (
                "No issues were reported for this file.\n\n"
                "The analyzer did not flag syntax, logic, smell, or security problems in its rule-based pass. "
                "With Ollama enabled, you may still get deeper commentary on larger modules; this run found nothing to list."
            )
        return (
            "No issues were listed for this file, but the fix step produced a different version.\n\n"
            "Compare the before and after panels to see edits. If this looks unexpected, try re-running with Ollama "
            "or inspect the pipeline logs."
        )

    lines = ["What is wrong:", "- The analyzer reported the following issues:"]
    for b in bugs[:8]:
        loc = f" (line {b.line})" if b.line else ""
        lines.append(f"  • [{b.category}]{loc} {b.description}")
    lines.append("")
    lines.append("Why it is wrong:")
    lines.append("- Syntax errors stop the program from running; security issues can allow attacks; smells make code harder to maintain.")
    lines.append("")
    lines.append("How the fix works:")
    if code.strip() == fixed.strip():
        lines.append("- No automatic text change was applied; review the bug list and edit manually, or run with Ollama for an AI-generated fix.")
    else:
        lines.append("- The suggested code applies small safe transformations (or an LLM rewrite) so behavior is preserved while removing the reported problems.")
    return "\n".join(lines)


def explain(code: str, fixed: str, bugs: list[BugReport], use_llm: bool) -> tuple[str, bool, str | None]:
    # Avoid LLM + generic prompts when there is nothing to explain (common for clean repo files).
    if not bugs and code.strip() == fixed.strip():
        return _fallback_explanation(code, fixed, bugs), False, None
    if use_llm:
        text, model = llm_service.generate_explanation(code, fixed)
        if text:
            return text, True, model
    return _fallback_explanation(code, fixed, bugs), False, None
