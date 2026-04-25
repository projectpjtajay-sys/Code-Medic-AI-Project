"""
Code Analyzer Agent

Responsibilities:
- Resolve language (see utils.language)
- Python: ast parse + symbols
- Other languages: heuristic structure (regex / markers) for the demo
"""

from __future__ import annotations

import ast
import logging
import re
from typing import Any

from app.schemas.analysis import CodeStructure
from app.utils.language import detect_language

logger = logging.getLogger(__name__)


def _extract_js_functions(code: str) -> list[str]:
    names: list[str] = []
    for m in re.finditer(r"\bfunction\s+(\w+)\s*\(", code):
        names.append(m.group(1))
    for m in re.finditer(r"\b(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(", code):
        names.append(m.group(1))
    return sorted(set(names))


def _extract_js_top_vars(code: str) -> list[str]:
    names: list[str] = []
    for m in re.finditer(r"^(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=", code, re.MULTILINE):
        names.append(m.group(1))
    return sorted(set(names))[:40]


def _extract_java_types(code: str) -> tuple[list[str], list[str]]:
    classes: list[str] = []
    funcs: list[str] = []
    for m in re.finditer(
        r"\b(?:public|private|protected)?\s*(?:static\s+)?(?:final\s+)?(?:class|interface|enum)\s+(\w+)",
        code,
    ):
        classes.append(m.group(1))
    for m in re.finditer(
        r"\b(?:public|private|protected)?\s*(?:static\s+)?[\w.<>,\[\]]+\s+(\w+)\s*\([^)]*\)\s*(?:throws\s+[\w\s,]+)?\s*\{",
        code,
    ):
        funcs.append(m.group(1))
    return sorted(set(classes)), sorted(set(funcs))[:40]


def _extract_c_functions(code: str) -> list[str]:
    names: list[str] = []
    for m in re.finditer(
        r"^\s*(?:static\s+)?(?:inline\s+)?(?:[\w*]+\s+)+\*?\s*(\w+)\s*\([^;]*\)\s*\{",
        code,
        re.MULTILINE,
    ):
        names.append(m.group(1))
    return sorted(set(names))[:40]


def _html_summary(code: str) -> tuple[list[str], list[str]]:
    tags: set[str] = set()
    for m in re.finditer(r"<\s*([a-zA-Z][a-zA-Z0-9:-]*)", code):
        tags.add(m.group(1).lower())
    ids: list[str] = []
    for m in re.finditer(r"\bid\s*=\s*[\"']([^\"']+)[\"']", code):
        ids.append(m.group(1))
    return sorted(tags)[:40], sorted(set(ids))[:20]


def analyze_code(code: str, language_hint: str | None) -> CodeStructure:
    lang = detect_language(code, language_hint)
    notes: list[str] = []

    if lang == "python":
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return CodeStructure(
                language="python",
                parse_ok=False,
                parse_error=f"SyntaxError line {e.lineno}: {e.msg}",
                raw_notes=[str(e)],
            )

        functions: list[str] = []
        classes: list[str] = []
        top_vars: list[str] = []

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append(node.name)
            elif isinstance(node, ast.ClassDef):
                classes.append(node.name)
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        top_vars.append(t.id)

        return CodeStructure(
            language="python",
            functions=sorted(set(functions)),
            classes=sorted(set(classes)),
            variables_top_level=sorted(set(top_vars))[:40],
            parse_ok=True,
            raw_notes=notes,
        )

    if lang in ("javascript", "react", "angular"):
        notes.append(f"{lang}: structure from regex heuristics (not a full AST).")
        return CodeStructure(
            language=lang,
            functions=_extract_js_functions(code),
            classes=[],
            variables_top_level=_extract_js_top_vars(code),
            parse_ok=True,
            raw_notes=notes,
        )

    if lang == "java":
        notes.append("Java: structure from regex heuristics.")
        classes, funcs = _extract_java_types(code)
        return CodeStructure(
            language="java",
            functions=funcs,
            classes=classes,
            variables_top_level=[],
            parse_ok=True,
            raw_notes=notes,
        )

    if lang in ("c", "cpp"):
        notes.append(f"{lang.upper()}: structure from regex heuristics.")
        funcs = _extract_c_functions(code)
        return CodeStructure(
            language=lang,
            functions=funcs,
            classes=[],
            variables_top_level=[],
            parse_ok=True,
            raw_notes=notes,
        )

    if lang == "html":
        notes.append("HTML: tag/id summary only (no DOM AST).")
        tags, ids = _html_summary(code)
        return CodeStructure(
            language="html",
            functions=[],
            classes=[],
            variables_top_level=ids,
            parse_ok=True,
            raw_notes=notes + [f"tags_sample: {', '.join(tags[:12])}" if tags else "no tags parsed"],
        )

    notes.append("Fallback: treated as JavaScript heuristics.")
    return CodeStructure(
        language="javascript",
        functions=_extract_js_functions(code),
        classes=[],
        variables_top_level=_extract_js_top_vars(code),
        parse_ok=True,
        raw_notes=notes,
    )


def structure_dict(structure: CodeStructure) -> dict[str, Any]:
    return structure.model_dump()
