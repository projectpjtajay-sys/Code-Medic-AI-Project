"""Language detection helpers (Python vs JavaScript heuristics)."""

import re


def _looks_like_python(code: str) -> bool:
    if re.search(r"^\s*def\s+\w+\s*\(", code, re.MULTILINE):
        return True
    if re.search(r"^\s*(from\s+\w+\s+import|import\s+\w+)", code, re.MULTILINE):
        return True
    return False


def detect_language(code: str, hint: str | None) -> str:
    if hint:
        h = hint.strip().lower()
        if h in ("py", "python"):
            return "python"
        if h in ("js", "javascript", "mjs", "cjs"):
            # UI mistake: Python pasted while JS selected — still analyze as Python.
            if _looks_like_python(code):
                return "python"
            return "javascript"
    sample = code[:2000].lstrip()
    if sample.startswith("#!") and "python" in sample.lower():
        return "python"
    # Heuristic: JS often uses const/let/function at top level
    lowered = code.lower()
    if "def " in code and ("import " in code or "__name__" in code):
        return "python"
    if "function " in lowered or "const " in lowered or "let " in lowered:
        return "javascript"
    if "def " in code:
        return "python"
    return "javascript"
