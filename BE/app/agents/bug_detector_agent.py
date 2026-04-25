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

from app.config import settings
from app.schemas.analysis import BugReport, CodeStructure
from app.services import llm_service
from app.utils.js_json_safety import js_string_literal_decodes_to_valid_json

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
                rule_id="python/parse-error",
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
                    rule_id="python/bare-except",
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
                        rule_id="python/eval",
                    )
                )

    lines = code.splitlines()
    for i, line in enumerate(lines, start=1):
        if "==" in line and " True" in line and "if " in line:
            if re.search(r"==\s*True\b", line):
                bugs.append(
                    BugReport(
                        line=i,
                        description="Avoid `== True`; use `is True` for a strict boolean check, or `if cond:` when `cond` is already a proper boolean flag.",
                        category="smell",
                        severity="low",
                        rule_id="python/compare-true",
                    )
                )

    return bugs


def _rule_javascript(code: str, _structure: CodeStructure) -> list[BugReport]:
    bugs: list[BugReport] = []
    lines = code.splitlines()
    for i, line in enumerate(lines, start=1):
        stripped = line.strip()
        if "eval(" in line and not stripped.startswith("//"):
            m = re.search(r"\beval\s*\(\s*((['\"])(?:\\.|(?!\2).)*\2)\s*\)", line)
            if m:
                if not js_string_literal_decodes_to_valid_json(m.group(1)):
                    bugs.append(
                        BugReport(
                            line=i,
                            description=(
                                "eval() runs arbitrary JavaScript. This call uses a string that is not valid JSON, "
                                "so it cannot be safely replaced with JSON.parse; refactor without eval."
                            ),
                            category="security",
                            severity="high",
                            rule_id="javascript/eval-unsafe",
                        )
                    )
            else:
                bugs.append(
                    BugReport(
                        line=i,
                        description="eval() with a non-literal argument is high risk; avoid dynamic code execution.",
                        category="security",
                        severity="high",
                        rule_id="javascript/eval-dynamic",
                    )
                )
        if "JSON.parse(" in line:
            for m in re.finditer(
                r"JSON\.parse\s*\(\s*((['\"])(?:\\.|(?!\2).)*\2)\s*\)",
                line,
            ):
                if not js_string_literal_decodes_to_valid_json(m.group(1)):
                    bugs.append(
                        BugReport(
                            line=i,
                            description=(
                                "JSON.parse() will throw: the string literal is not valid JSON. "
                                "This often appears after a bad eval→JSON.parse replacement."
                            ),
                            category="logic",
                            severity="high",
                            rule_id="javascript/json-parse-invalid",
                        )
                    )
        if "innerHTML" in line and "+" in line:
            bugs.append(
                BugReport(
                    line=i,
                    description="Assigning concatenated strings to innerHTML can lead to XSS; prefer textContent or sanitization.",
                    category="security",
                    severity="high",
                    rule_id="javascript/innerhtml-concat",
                )
            )
        if "var " in line and stripped.startswith("var"):
            bugs.append(
                BugReport(
                    line=i,
                    description="Prefer const/let over var for block scoping.",
                    category="smell",
                    severity="low",
                    rule_id="javascript/var",
                )
            )
    return bugs


def _rule_react_extra(code: str) -> list[BugReport]:
    bugs: list[BugReport] = []
    lines = code.splitlines()
    for i, line in enumerate(lines, start=1):
        if "dangerouslySetInnerHTML" in line:
            bugs.append(
                BugReport(
                    line=i,
                    description="dangerouslySetInnerHTML bypasses React escaping; only use with fully trusted HTML.",
                    category="security",
                    severity="high",
                    rule_id="react/dangerously-set-inner-html",
                )
            )
    return bugs


def _rule_angular_extra(code: str) -> list[BugReport]:
    bugs: list[BugReport] = []
    lines = code.splitlines()
    for i, line in enumerate(lines, start=1):
        if "bypassSecurityTrust" in line:
            bugs.append(
                BugReport(
                    line=i,
                    description="DomSanitizer bypass methods disable XSS protections; use only with trusted content.",
                    category="security",
                    severity="high",
                    rule_id="angular/bypass-security-trust",
                )
            )
    return bugs


def _rule_java(code: str, _structure: CodeStructure) -> list[BugReport]:
    bugs: list[BugReport] = []
    lines = code.splitlines()
    for i, line in enumerate(lines, start=1):
        if "Runtime.getRuntime().exec" in line or re.search(r"ProcessBuilder\s*\(", line):
            bugs.append(
                BugReport(
                    line=i,
                    description="Process execution from user-influenced input is high risk; validate input and avoid shell injection.",
                    category="security",
                    severity="high",
                    rule_id="java/process-exec",
                )
            )
        if re.search(r"catch\s*\([^)]+\)\s*\{\s*\}", line):
            bugs.append(
                BugReport(
                    line=i,
                    description="Empty catch block swallows errors; log or handle explicitly.",
                    category="smell",
                    severity="medium",
                    rule_id="java/empty-catch",
                )
            )
        if re.search(r"==\s*true\b", line) and "if" in line:
            bugs.append(
                BugReport(
                    line=i,
                    description="Avoid == true on booleans; use the boolean directly or Boolean.TRUE.equals(x) for boxed types.",
                    category="smell",
                    severity="low",
                    rule_id="java/compare-true",
                )
            )
    return bugs


def _rule_c_family(code: str, lang: str) -> list[BugReport]:
    bugs: list[BugReport] = []
    prefix = "c" if lang == "c" else "cpp"
    lines = code.splitlines()
    for i, line in enumerate(lines, start=1):
        if "gets(" in line:
            bugs.append(
                BugReport(
                    line=i,
                    description="gets() is unsafe (no bounds check); use fgets() or similar.",
                    category="security",
                    severity="critical",
                    rule_id=f"{prefix}/gets",
                )
            )
        if re.search(r"\bstrcpy\s*\(", line):
            bugs.append(
                BugReport(
                    line=i,
                    description="strcpy can overflow the destination; prefer strncpy, strcpy_s, or snprintf.",
                    category="security",
                    severity="high",
                    rule_id=f"{prefix}/strcpy",
                )
            )
        if re.search(r"\bsprintf\s*\(", line) and not re.search(r"snprintf\s*\(", line):
            bugs.append(
                BugReport(
                    line=i,
                    description="sprintf can overflow; use snprintf with explicit buffer size.",
                    category="security",
                    severity="high",
                    rule_id=f"{prefix}/sprintf",
                )
            )
        if re.search(r'scanf\s*\(\s*"%s"', line) or re.search(r"scanf\s*\(\s*'%s'", line):
            bugs.append(
                BugReport(
                    line=i,
                    description='scanf with "%s" has no width limit; use %Ns or fgets + sscanf.',
                    category="security",
                    severity="high",
                    rule_id=f"{prefix}/scanf-unbounded",
                )
            )
    return bugs


def _rule_html(code: str, _structure: CodeStructure) -> list[BugReport]:
    bugs: list[BugReport] = []
    lines = code.splitlines()
    for i, line in enumerate(lines, start=1):
        low = line.lower()
        if "eval(" in low:
            bugs.append(
                BugReport(
                    line=i,
                    description="Avoid eval in HTML/scripts; it executes arbitrary code.",
                    category="security",
                    severity="high",
                    rule_id="html/eval",
                )
            )
        if re.search(r"on\w+\s*=\s*[\"'][^\"']*eval\s*\(", low):
            bugs.append(
                BugReport(
                    line=i,
                    description="Inline handler invoking eval is unsafe; use external scripts and strict CSP.",
                    category="security",
                    severity="high",
                    rule_id="html/inline-eval",
                )
            )
        if re.search(r"href\s*=\s*[\"']javascript:", low):
            bugs.append(
                BugReport(
                    line=i,
                    description="javascript: URLs can execute code; prefer real URLs or button handlers.",
                    category="security",
                    severity="medium",
                    rule_id="html/javascript-url",
                )
            )
    return bugs


def _bugs_for_language(code: str, structure: CodeStructure) -> list[BugReport]:
    lang = structure.language
    if lang == "python":
        return _rule_python(code, structure)
    if lang == "javascript":
        return _rule_javascript(code, structure)
    if lang == "react":
        bugs = _rule_javascript(code, structure)
        bugs.extend(_rule_react_extra(code))
        return bugs
    if lang == "angular":
        bugs = _rule_javascript(code, structure)
        bugs.extend(_rule_angular_extra(code))
        return bugs
    if lang == "java":
        return _rule_java(code, structure)
    if lang == "c":
        return _rule_c_family(code, "c")
    if lang == "cpp":
        return _rule_c_family(code, "cpp")
    if lang == "html":
        return _rule_html(code, structure)
    return _rule_javascript(code, structure)


def detect_bugs(code: str, structure: CodeStructure, use_llm: bool) -> tuple[list[BugReport], bool, str | None]:
    """
    Returns (bugs, llm_used_for_bugs, ollama_model).
    """
    llm_used = False
    model_used: str | None = None

    bugs = _bugs_for_language(code, structure)

    skip_llm_bug_pass = (settings.skip_llm_when_rules_find_bugs and bool(bugs)) or (
        not bugs and not settings.llm_supplement_if_rules_clean
    )
    if use_llm and not skip_llm_bug_pass:
        text, model = llm_service.generate_bug_analysis(code)
        if text:
            llm_used = True
            model_used = model
            parsed = llm_service.parse_bug_lines(text)
            for item in parsed:
                ln = item.get("line")
                rid = f"llm/line-{ln}" if ln is not None else "llm/structured"
                bugs.append(
                    BugReport(
                        line=ln,
                        description=item["description"],
                        category=str(item.get("category", "llm")),
                        severity=str(item.get("severity", "medium")),
                        rule_id=rid,
                    )
                )
            if not parsed and "no issues" not in text.lower():
                bugs.append(
                    BugReport(
                        line=None,
                        description=text[:2000],
                        category="llm",
                        severity="medium",
                        rule_id="llm/unstructured",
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
