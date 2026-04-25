"""Filter bugs by minimum severity (for API `min_severity` option)."""

from __future__ import annotations

from app.schemas.analysis import BugReport

_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3, "info": 0}


def _rank(sev: str) -> int:
    s = (sev or "medium").lower()
    if "critical" in s or "error" in s:
        return _ORDER["critical"]
    if "high" in s:
        return _ORDER["high"]
    if "warn" in s or "medium" in s:
        return _ORDER["medium"]
    if "low" in s or "info" in s:
        return _ORDER["low"]
    return _ORDER["medium"]


def filter_by_min_severity(bugs: list[BugReport], min_severity: str | None) -> list[BugReport]:
    if not min_severity or not min_severity.strip():
        return bugs
    floor = _rank(min_severity.strip())
    return [b for b in bugs if _rank(b.severity) >= floor]
