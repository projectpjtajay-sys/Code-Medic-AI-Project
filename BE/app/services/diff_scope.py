"""Line numbers touched when comparing base vs head (for diff-scoped analysis)."""

from __future__ import annotations

import difflib


def changed_line_numbers_in_head(base: str, head: str) -> set[int]:
    """
    1-based line numbers in `head` that participate in a diff hunk (approximation).

    Includes ±1 line context around each changed head line for bug anchoring.
    """
    a = base.splitlines()
    b = head.splitlines()
    sm = difflib.SequenceMatcher(a=a, b=b)
    touched: set[int] = set()
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        for j in range(j1, j2):
            ln = j + 1
            touched.add(ln)
            touched.add(ln - 1)
            touched.add(ln + 1)
    return {n for n in touched if n >= 1}


def filter_bugs_to_diff(bugs: list, head_lines: set[int]) -> list:
    """Keep bugs whose line is in head_lines, or line is None (file-level)."""
    out = []
    for b in bugs:
        if b.line is None:
            out.append(b)
        elif b.line in head_lines:
            out.append(b)
    return out
