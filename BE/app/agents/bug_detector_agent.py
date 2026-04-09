"""
Bug Detector Agent

Combines:
- Deterministic rules (syntax via AST, smells, basic security patterns)
- Optional LLM output from llm_service when Ollama is available

Agent flow: Code Analyzer runs first; this agent consumes code + language.
"""

from __future__ import annotations

import ast
import logging
import re

from app.schemas.analysis import BugReport, CodeStructure
from app.services import llm_service

logger = logging.getLogger(__name__)


def _rule_python(code: str, structure: CodeStructure) -> list[BugReport]:
    bugs: list[BugReport] = []

    if not structure.parse_ok and structure.parse_error:
        # lineno from parse_error when possible
        line = None
        m = re.search(r"line (\d+)", structure.parse_error)
        if m:
            line = int(m.group(1))
        bugs.append(
            BugReport(
                line=line,
                description=structure.parse_error or "Python syntax error",
                category="syntax",
                severity="high",
            )
        )
        return bugs

    try:
        tree = ast.parse(code)
    except SyntaxError:
        return bugs

    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            bugs.append(
                BugReport(
                    line=node.lineno,
                    description="Bare except catches all exceptions including KeyboardInterrupt; use 'except Exception:' or specific types.",
                    category="smell",
                    severity="medium",
                )
            )
        if isinstance(node, ast.Compare):
            # accidental empty body not in Compare; look for '== True'
            pass
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "eval":
                bugs.append(
                    BugReport(
                        line=node.lineno,
                        description="Use of eval() is dangerous; avoid executing dynamic strings.",
                        category="security",
                        severity="high",
                    )
                )

    lines = code.splitlines()
    for i, line in enumerate(lines, start=1):
        if "==" in line and " True" in line and "if " in line:
            if re.search(r"==\s*True\b", line):
                bugs.append(
                    BugReport(
                        line=i,
                        description="Comparing to True with == is redundant; use `if cond:` instead of `if cond == True:`.",
                        category="smell",
                        severity="low",
                    )
                )

    return bugs


def _rule_javascript(code: str, _structure: CodeStructure) -> list[BugReport]:
    bugs: list[BugReport] = []
    lines = code.splitlines()
    for i, line in enumerate(lines, start=1):
        if "eval(" in line and not line.strip().startswith("//"):
            bugs.append(
                BugReport(
                    line=i,
                    description="eval() can execute arbitrary code; avoid in production.",
                    category="security",
                    severity="high",
                )
            )
        if "innerHTML" in line and "+" in line:
            bugs.append(
                BugReport(
                    line=i,
                    description="Assigning concatenated strings to innerHTML can lead to XSS; prefer textContent or sanitization.",
                    category="security",
                    severity="high",
                )
            )
        if "var " in line and line.strip().startswith("var"):
            bugs.append(
                BugReport(
                    line=i,
                    description="Prefer const/let over var for block scoping.",
                    category="smell",
                    severity="low",
                )
            )
    return bugs


def detect_bugs(code: str, structure: CodeStructure, use_llm: bool) -> tuple[list[BugReport], bool, str | None]:
    """
    Returns (bugs, llm_used_for_bugs, ollama_model).
    """
    llm_used = False
    model_used: str | None = None

    if structure.language == "python":
        bugs = _rule_python(code, structure)
    else:
        bugs = _rule_javascript(code, structure)

    if use_llm:
        text, model = llm_service.generate_bug_analysis(code)
        if text:
            llm_used = True
            model_used = model
            parsed = llm_service.parse_bug_lines(text)
            for item in parsed:
                bugs.append(
                    BugReport(
                        line=item.get("line"),
                        description=item["description"],
                        category=str(item.get("category", "llm")),
                        severity=str(item.get("severity", "medium")),
                    )
                )
            if not parsed and "no issues" not in text.lower():
                bugs.append(
                    BugReport(
                        line=None,
                        description=text[:2000],
                        category="llm",
                        severity="medium",
                    )
                )

    # De-duplicate similar lines
    seen: set[tuple[int | None, str, str]] = set()
    unique: list[BugReport] = []
    for b in bugs:
        key = (b.line, b.description[:120], b.category)
        if key in seen:
            continue
        seen.add(key)
        unique.append(b)

    return unique, llm_used, model_used
