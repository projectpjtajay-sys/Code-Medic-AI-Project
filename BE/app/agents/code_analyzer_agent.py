"""
Code Analyzer Agent

Responsibilities:
- Confirm programming language (Python / JavaScript)
- Parse Python with ast; for JS, lightweight structure via regex/heuristics
- Extract functions, classes, top-level names for explainability in the UI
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

    # JavaScript: no full AST in stdlib — surface-level structure for the demo.
    notes.append("JavaScript: structure extracted with heuristics (not a full AST).")
    return CodeStructure(
        language="javascript",
        functions=_extract_js_functions(code),
        classes=[],  # class Name { } could be added later
        variables_top_level=_extract_js_top_vars(code),
        parse_ok=True,
        raw_notes=notes,
    )


def structure_dict(structure: CodeStructure) -> dict[str, Any]:
    return structure.model_dump()
