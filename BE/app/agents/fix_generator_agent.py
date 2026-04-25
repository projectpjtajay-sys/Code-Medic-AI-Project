"""
Fix Generator Agent

Primary: LLM suggests full corrected file (Ollama).
Fallback: Python — bare except, == True/False → is True/False, safe eval → ast.literal_eval.
Fallback: JavaScript — safe eval → JSON.parse (JSON text literals only), innerHTML concat → textContent with preserved segments, var → let.
"""

from __future__ import annotations

import ast
import logging
import re

from app.schemas.analysis import BugReport, CodeStructure
from app.services import llm_service
from app.utils.js_json_safety import js_string_literal_decodes_to_valid_json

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


class _EvalToLiteralEvalWhenSafe(ast.NodeTransformer):
    """
    Replace eval(s) with ast.literal_eval(s) only when s is a string constant whose
    contents are valid for literal_eval. Skips variables and expression strings like '1+1'
    so runtime behavior stays the same as the original eval.
    """

    def __init__(self) -> None:
        self.replaced_any = False

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        if not (isinstance(node.func, ast.Name) and node.func.id == "eval"):
            return node
        if len(node.args) != 1 or node.keywords:
            return node
        arg0 = node.args[0]
        if not (isinstance(arg0, ast.Constant) and isinstance(arg0.value, str)):
            return node
        try:
            ast.literal_eval(arg0.value)
        except (ValueError, SyntaxError, TypeError):
            return node
        self.replaced_any = True
        return ast.Call(
            func=ast.Attribute(
                value=ast.Name(id="ast", ctx=ast.Load()),
                attr="literal_eval",
                ctx=ast.Load(),
            ),
            args=node.args,
            keywords=[],
        )


def _replace_eval_with_literal_eval(code: str) -> str:
    """
    Rule-based security fix: eval(string_literal) → ast.literal_eval(...) when the literal
    is valid for literal_eval. Variable arguments and expression strings (e.g. '1+1') are
    left unchanged so behavior matches the original code.
    """
    if "eval(" not in code:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code

    if not isinstance(tree, ast.Module):
        return code

    xf = _EvalToLiteralEvalWhenSafe()
    new_tree = xf.visit(tree)
    ast.fix_missing_locations(new_tree)
    if (
        xf.replaced_any
        and isinstance(new_tree, ast.Module)
        and not _module_imports_ast(new_tree)
    ):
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
    # 3) if x == True / False → is True / is False (same semantics as == for bool literals;
    #    avoids `if x:` which breaks checks like `self.name == True` when name is a string)
    fixed = re.sub(r"if\s+([^:=\n]+?)\s*==\s*True\s*:", r"if \1 is True:", fixed)
    fixed = re.sub(r"if\s+([^:=\n]+?)\s*==\s*False\s*:", r"if \1 is False:", fixed)
    return fixed


_JS_EVAL_LITERAL = re.compile(r"\beval\s*\(\s*((['\"])(?:\\.|(?!\2).)*\2)\s*\)")


def _js_escape_for_double_quoted_literal(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _js_escape_for_single_quoted_literal(s: str) -> str:
    return s.replace("\\", "\\\\").replace("'", "\\'")


def _innerhtml_to_textcontent_double(m: re.Match[str]) -> str:
    el, left, mid, right = m.group(1), m.group(2), m.group(3), m.group(4)
    lq = _js_escape_for_double_quoted_literal(left)
    rq = _js_escape_for_double_quoted_literal(right)
    return f'{el}.textContent = "{lq}" + String({mid}) + "{rq}";'


def _innerhtml_to_textcontent_single(m: re.Match[str]) -> str:
    el, left, mid, right = m.group(1), m.group(2), m.group(3), m.group(4)
    lq = _js_escape_for_single_quoted_literal(left)
    rq = _js_escape_for_single_quoted_literal(right)
    return f"{el}.textContent = '{lq}' + String({mid}) + '{rq}';"


def _replace_eval_with_json_parse_if_safe(match: re.Match[str]) -> str:
    quoted = match.group(1)
    if js_string_literal_decodes_to_valid_json(quoted):
        return "JSON.parse(" + quoted + ")"
    return match.group(0)


def _fallback_fix_javascript(code: str, _bugs: list[BugReport]) -> str:
    fixed = code
    # 1) innerHTML = "A" + x + "B" → textContent = "A" + String(x) + "B" (quoted literals; XSS-safe text)
    fixed = re.sub(
        r"(\w+)\.innerHTML\s*=\s*\"([^\"]*)\"\s*\+\s*(\w+)\s*\+\s*\"([^\"]*)\"\s*;?",
        _innerhtml_to_textcontent_double,
        fixed,
    )
    fixed = re.sub(
        r"(\w+)\.innerHTML\s*=\s*\'([^\']*)\'\s*\+\s*(\w+)\s*\+\s*\'([^\']*)\'\s*;?",
        _innerhtml_to_textcontent_single,
        fixed,
    )
    # 2) eval("valid JSON text only") → JSON.parse(same literal); leave unsafe eval unchanged
    fixed = _JS_EVAL_LITERAL.sub(_replace_eval_with_json_parse_if_safe, fixed)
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

    lang = structure.language
    if lang == "python":
        return _fallback_fix_python(code, bugs), False, None
    if lang in ("javascript", "react", "angular"):
        return _fallback_fix_javascript(code, bugs), False, None
    # Java / C / C++ / HTML: no deterministic auto-fix in this demo (LLM path above may still apply).
    return code, False, None
