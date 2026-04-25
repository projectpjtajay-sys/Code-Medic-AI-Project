"""
Strip findings on lines marked with codemedic-ignore (same line or line above).

Supports:
  Python:  # codemedic-ignore  or  # codemedic-ignore: reason
  JS/Java/C-like: // codemedic-ignore
  HTML: <!-- codemedic-ignore -->
"""

from __future__ import annotations

import re

from app.schemas.analysis import BugReport

_PY_IGNORE = re.compile(r"#\s*codemedic-ignore\b", re.IGNORECASE)
_JS_IGNORE = re.compile(r"//\s*codemedic-ignore\b", re.IGNORECASE)
_HTML_IGNORE = re.compile(r"<!--\s*codemedic-ignore\b", re.IGNORECASE)


def line_has_ignore_directive(line: str) -> bool:
    s = line.strip()
    return bool(_PY_IGNORE.search(s) or _JS_IGNORE.search(s) or _HTML_IGNORE.search(s))


def apply_ignore_directives(code: str, bugs: list[BugReport]) -> list[BugReport]:
    lines = code.splitlines()
    if not lines:
        return bugs

    def ignored_for_line(line_no: int) -> bool:
        if line_no < 1 or line_no > len(lines):
            return False
        if line_has_ignore_directive(lines[line_no - 1]):
            return True
        if line_no >= 2 and line_has_ignore_directive(lines[line_no - 2]):
            return True
        return False

    out: list[BugReport] = []
    for b in bugs:
        if b.line is not None and ignored_for_line(b.line):
            continue
        out.append(b)
    return out
