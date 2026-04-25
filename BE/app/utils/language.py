"""Language detection: hints + light heuristics for supported languages."""

import re

# Normalized ids used across analyzer, detector, and GitHub path hints.
KNOWN_HINTS = frozenset(
    {
        "python",
        "javascript",
        "java",
        "c",
        "cpp",
        "html",
        "react",
        "angular",
    }
)


def _looks_like_python(code: str) -> bool:
    if re.search(r"^\s*def\s+\w+\s*\(", code, re.MULTILINE):
        return True
    if re.search(r"^\s*(from\s+\w+\s+import|import\s+\w+)", code, re.MULTILINE):
        return True
    return False


def _looks_like_html(code: str) -> bool:
    s = code.lstrip()[:4000].lower()
    if "<!doctype html" in s or s.startswith("<html"):
        return True
    if re.search(r"<\s*(html|head|body|div|span|script|style)\b", s):
        return True
    return False


def _looks_like_java(code: str) -> bool:
    s = code[:4000]
    if re.search(r"\bpublic\s+class\s+\w+", s):
        return True
    if re.search(r"\bimport\s+java\.[\w.]+;", s):
        return True
    if re.search(r"\bvoid\s+main\s*\(\s*String\s*\[\s*\]\s*\w*\s*\)", s):
        return True
    return False


def _looks_like_cpp(code: str) -> bool:
    s = code[:4000]
    if re.search(r"\b(std::|namespace\s+\w+|template\s*<)", s):
        return True
    if re.search(r"\bclass\s+\w+\s*:\s*public\s+", s):
        return True
    return False


def _looks_like_c(code: str) -> bool:
    s = code[:4000]
    if re.search(r"\b(package|public\s+class|import\s+java\.)\b", s):
        return False
    if "#include" in s:
        return True
    # Pasted mains / tiny snippets (avoid complex paren matching)
    if re.search(r"\b(?:int|void|char)\s+main\s*\(", s):
        return True
    return False


def _looks_like_angular(code: str) -> bool:
    s = code[:6000]
    if "@Component" in s or "@Injectable" in s or "@NgModule" in s:
        return True
    if re.search(r"from\s+['\"]@angular/", s):
        return True
    return False


def _looks_like_react(code: str) -> bool:
    s = code[:6000]
    if re.search(r"from\s+['\"]react['\"]", s, re.IGNORECASE):
        return True
    if re.search(r"import\s+React\b", s):
        return True
    if re.search(r"<\s*[A-Z][A-Za-z0-9]*\s+", s):  # JSX component-ish
        return True
    return False


def _looks_like_javascript(code: str) -> bool:
    lowered = code.lower()
    if "function " in lowered or "const " in lowered or "let " in lowered:
        return True
    if "=>" in code and ("{" in code or "(" in code):
        return True
    return False


def detect_language(code: str, hint: str | None) -> str:
    if hint:
        h = hint.strip().lower()
        if h == "auto" or not h:
            pass
        elif h in ("py", "python"):
            return "python"
        elif h in ("js", "javascript", "mjs", "cjs"):
            if re.search(r"^\s*def\s+\w+\s*\(", code, re.MULTILINE):
                return "python"
            return "javascript"
        elif h in ("java",):
            return "java"
        elif h in ("c",):
            return "c"
        elif h in ("cpp", "c++", "cxx"):
            return "cpp"
        elif h in ("html", "htm"):
            return "html"
        elif h in ("react", "tsx", "jsx"):
            if re.search(r"^\s*def\s+\w+\s*\(", code, re.MULTILINE):
                return "python"
            return "react"
        elif h in ("angular", "ng"):
            if re.search(r"^\s*def\s+\w+\s*\(", code, re.MULTILINE):
                return "python"
            return "angular"
        elif h in KNOWN_HINTS:
            return h

    sample = code[:4000].lstrip()

    if sample.startswith("#!") and "python" in sample.lower():
        return "python"
    if _looks_like_python(code) and not _looks_like_html(code):
        if "def " in code and ("import " in code or "__name__" in code):
            return "python"

    if _looks_like_html(code) and "<" in sample:
        if _looks_like_react(code) or _looks_like_angular(code):
            # Template or mixed: prefer framework if strong signals
            if _looks_like_angular(code) and not _looks_like_react(code):
                return "angular"
            if _looks_like_react(code):
                return "react"
        return "html"

    if _looks_like_java(code) and not _looks_like_javascript(code):
        return "java"

    if _looks_like_cpp(code) and _looks_like_c(code):
        return "cpp"
    if _looks_like_cpp(code):
        return "cpp"
    if _looks_like_c(code) and "#include" in sample:
        return "c"
    if _looks_like_c(code):
        return "c"

    if _looks_like_angular(code):
        return "angular"
    if _looks_like_react(code):
        return "react"

    if "def " in code and ("import " in code or "__name__" in code):
        return "python"
    if _looks_like_javascript(code):
        return "javascript"

    if "def " in code:
        return "python"
    return "javascript"
