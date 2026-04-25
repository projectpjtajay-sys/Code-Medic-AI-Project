"""Shared checks for JS string literals vs JSON.parse / eval replacement safety."""

from __future__ import annotations

import ast
import json


def js_string_literal_decodes_to_valid_json(quoted: str) -> bool:
    """
    `quoted` is a source fragment like '"42"' or "'[1,2]'" (Python ast.literal_eval compatible).
    True iff the decoded text is valid input for JSON.parse in JavaScript.
    """
    try:
        inner = ast.literal_eval(quoted)
    except (ValueError, SyntaxError, TypeError):
        return False
    if not isinstance(inner, str):
        return False
    try:
        json.loads(inner)
    except json.JSONDecodeError:
        return False
    return True
