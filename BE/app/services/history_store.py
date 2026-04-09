"""
Append-only analysis history backed by a JSON file under BE/data/.

Thread-safe for single-process uvicorn; good enough for demos and local dev.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.schemas.analysis import AnalyzeCodeResponse, AnalyzeGitHubResponse, BugReport
from app.schemas.history import HistoryEntry

logger = logging.getLogger(__name__)

_MAX_ENTRIES = 200
_LOCK = threading.Lock()


def _data_dir() -> Path:
    # BE/app/services/history_store.py -> parents[2] == BE/
    return Path(__file__).resolve().parents[2] / "data"


def _history_path() -> Path:
    p = _data_dir() / "analysis_history.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _count_severities(bugs: list[BugReport]) -> tuple[int, int, int]:
    critical = warning = info = 0
    for b in bugs:
        s = (b.severity or "").lower()
        if "critical" in s or "error" in s or "high" in s:
            critical += 1
        elif "warn" in s or "medium" in s:
            warning += 1
        else:
            info += 1
    return critical, warning, info


def _preview(code: str, limit: int = 140) -> str:
    one_line = re.sub(r"\s+", " ", (code or "").strip())
    if len(one_line) <= limit:
        return one_line
    return one_line[: limit - 1] + "…"


def _title_from_bugs(bugs: list[BugReport]) -> str:
    if not bugs:
        return "Analysis — no issues reported"
    return (bugs[0].description or "Issue")[:120]


def _summaries(bugs: list[BugReport], n: int = 5) -> list[str]:
    out: list[str] = []
    for b in bugs[:n]:
        line = f"L{b.line}: " if b.line is not None else ""
        out.append(f"{line}{b.description}".strip()[:200])
    return out


def _load_raw() -> list[dict]:
    path = _history_path()
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
    except Exception as e:
        logger.warning("Could not read history file %s: %s", path, e)
    return []


def _save_raw(rows: list[dict]) -> None:
    path = _history_path()
    path.write_text(json.dumps(rows, indent=2), encoding="utf-8")


def list_entries(*, limit: int = 100) -> list[HistoryEntry]:
    with _LOCK:
        raw = _load_raw()
    out: list[HistoryEntry] = []
    for row in reversed(raw[-limit:]):
        try:
            out.append(HistoryEntry.model_validate(row))
        except Exception:
            continue
    return out


def count_entries() -> int:
    with _LOCK:
        return len(_load_raw())


def append_code_analysis(code: str, resp: AnalyzeCodeResponse) -> HistoryEntry | None:
    crit, warn, inf = _count_severities(resp.bugs)
    entry = HistoryEntry(
        id=str(uuid.uuid4()),
        created_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        kind="code",
        title=_title_from_bugs(resp.bugs),
        language=resp.structure.language if resp.structure else None,
        bug_count=len(resp.bugs),
        critical_count=crit,
        warning_count=warn,
        info_count=inf,
        llm_used=resp.llm_used,
        ollama_available=resp.ollama_available,
        ollama_model=resp.ollama_model,
        code_preview=_preview(code),
        issue_summaries=_summaries(resp.bugs),
    )
    _append_dict(entry.model_dump(mode="json"))
    return entry


def append_github_analysis(resp: AnalyzeGitHubResponse) -> HistoryEntry | None:
    all_bugs: list[BugReport] = []
    for f in resp.files:
        all_bugs.extend(f.bugs)
    crit, warn, inf = _count_severities(all_bugs)
    title = f"{resp.owner}/{resp.repo}"
    if all_bugs:
        title = f"{title} — {_title_from_bugs(all_bugs)}"
    else:
        title = f"{title} — no issues"
    entry = HistoryEntry(
        id=str(uuid.uuid4()),
        created_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        kind="github",
        title=title[:200],
        language=None,
        bug_count=len(all_bugs),
        critical_count=crit,
        warning_count=warn,
        info_count=inf,
        llm_used=any(f.llm_used for f in resp.files),
        ollama_available=resp.ollama_available,
        ollama_model=None,
        code_preview=None,
        repo_owner=resp.owner,
        repo_name=resp.repo,
        file_count=len(resp.files),
        issue_summaries=_summaries(all_bugs),
    )
    _append_dict(entry.model_dump(mode="json"))
    return entry


def _append_dict(row: dict) -> None:
    try:
        with _LOCK:
            rows = _load_raw()
            rows.append(row)
            if len(rows) > _MAX_ENTRIES:
                rows = rows[-_MAX_ENTRIES:]
            _save_raw(rows)
    except Exception as e:
        logger.warning("Failed to append history entry: %s", e)


def delete_entry(entry_id: str) -> bool:
    with _LOCK:
        rows = _load_raw()
        new_rows = [r for r in rows if str(r.get("id")) != entry_id]
        if len(new_rows) == len(rows):
            return False
        _save_raw(new_rows)
        return True


def clear_all() -> int:
    with _LOCK:
        rows = _load_raw()
        n = len(rows)
        _save_raw([])
        return n


def storage_filename() -> str:
    return "data/analysis_history.json"
