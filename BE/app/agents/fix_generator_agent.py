"""
Fix Generator Agent

Primary: LLM suggests full corrected file (Ollama).
Fallback: Python — bare except, == True, eval → ast.literal_eval.
Fallback: JavaScript — eval → JSON.parse, innerHTML string-concat → textContent, var → let.
"""

from __future__ import annotations

import ast
import logging
import re

from app.schemas.analysis import BugReport, CodeStructure
from app.services import llm_service

logger = logging.getLogger(__name__)


def _module_imports_ast(tree: ast.Module) -> bool:
    for n in tree.body:
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name == "ast":
                    return True
        if isinstance(n, ast.ImportFrom) and n.module == "ast":
            return True
    return False


class _EvalToLiteralEval(ast.NodeTransformer):
    """Replace eval(expr) with ast.literal_eval(expr) when expr is a single positional arg."""

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == "eval":
            if len(node.args) == 1 and not node.keywords:
                return ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="ast", ctx=ast.Load()),
                        attr="literal_eval",
                        ctx=ast.Load(),
                    ),
                    args=node.args,
                    keywords=[],
                )
        return node


def _replace_eval_with_literal_eval(code: str) -> str:
    """
    Rule-based security fix: eval() → ast.literal_eval() (no arbitrary code execution).

    Only transforms simple calls eval(single_arg) with no keywords.
    """
    if "eval(" not in code:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code

    if not isinstance(tree, ast.Module):
        return code

    new_tree = _EvalToLiteralEval().visit(tree)
    ast.fix_missing_locations(new_tree)
    if isinstance(new_tree, ast.Module) and not _module_imports_ast(new_tree):
        new_tree.body.insert(
            0,
            ast.Import(names=[ast.alias(name="ast", asname=None)]),
        )
        ast.fix_missing_locations(new_tree)
    try:
        return ast.unparse(new_tree)
    except AttributeError:
        # Python < 3.9 (should not happen for this project)
        logger.warning("ast.unparse unavailable; skipping eval transform")
        return code


def _fallback_fix_python(code: str, _bugs: list[BugReport]) -> str:
    fixed = code
    # 1) Security: eval(...) → ast.literal_eval(...) (+ import ast)
    if "eval(" in fixed:
        fixed = _replace_eval_with_literal_eval(fixed)
    # 2) Bare except (own line only; does not match except ValueError / except Exception)
    fixed = re.sub(r"(?m)^(\s*)except\s*:\s*$", r"\1except Exception:", fixed)
    # 3) if x == True → if x:
    fixed = re.sub(r"if\s+([^:=\n]+)\s*==\s*True\s*:", r"if \1:", fixed)
    return fixed


def _fallback_fix_javascript(code: str, _bugs: list[BugReport]) -> str:
    fixed = code
    # 1) el.innerHTML = "left" + user + "right" → el.textContent = user (XSS demo fix)
    fixed = re.sub(
        r"(\w+)\.innerHTML\s*=\s*\"([^\"]*)\"\s*\+\s*(\w+)\s*\+\s*\"([^\"]*)\"\s*;?",
        r"\1.textContent = \3;",
        fixed,
    )
    fixed = re.sub(
        r"(\w+)\.innerHTML\s*=\s*\'([^\']*)\'\s*\+\s*(\w+)\s*\+\s*\'([^\']*)\'\s*;?",
        r"\1.textContent = \3;",
        fixed,
    )
    # 2) eval( → JSON.parse( (JSON text only; no arbitrary JS execution)
    if re.search(r"\beval\s*\(", fixed):
        fixed = (
            "// Safe: JSON.parse only accepts JSON text (replaces arbitrary-code eval)\n"
            + fixed
        )
        fixed = re.sub(r"\beval\s*\(", "JSON.parse(", fixed)
    # 3) var → let
    fixed = re.sub(r"\bvar\s+", "let ", fixed)
    return fixed


def generate_fix(
    code: str,
    structure: CodeStructure,
    bugs: list[BugReport],
    use_llm: bool,
) -> tuple[str, bool, str | None]:
    """
    Returns (fixed_code, llm_used, model).
    """
    if use_llm:
        text, model = llm_service.generate_fix(code)
        if text:
            extracted = llm_service.extract_fenced_code(text)
            if extracted:
                return extracted, True, model
            if len(text) > 20 and "```" not in text:
                return text, True, model

    if structure.language == "python":
        return _fallback_fix_python(code, bugs), False, None
    return _fallback_fix_javascript(code, bugs), False, None
