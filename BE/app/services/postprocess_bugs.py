"""Apply codemedic-ignore and min_severity after detection."""

from __future__ import annotations

from app.schemas.analysis import BugReport
from app.services.severity_filter import filter_by_min_severity
from app.utils.ignore_directives import apply_ignore_directives


def postprocess_bug_list(code: str, bugs: list[BugReport], min_severity: str | None) -> list[BugReport]:
    b = apply_ignore_directives(code, bugs)
    return filter_by_min_severity(b, min_severity)
