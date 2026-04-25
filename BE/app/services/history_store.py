"""
Analysis history in SQLite (BE/data/codemedic.sqlite3).

Migrates legacy analysis_history.json on first empty DB. Thread-safe for demo uvicorn.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.schemas.analysis import AnalyzeCodeResponse, AnalyzeGitHubResponse, BugReport
from app.schemas.history import HistoryEntry

logger = logging.getLogger(__name__)

_MAX_ENTRIES = 200
_LOCK = threading.Lock()
_DB_NAME = "codemedic.sqlite3"


def _data_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "data"


def _db_path() -> Path:
    d = _data_dir()
    d.mkdir(parents=True, exist_ok=True)
    return d / _DB_NAME


def _legacy_json_path() -> Path:
    return _data_dir() / "analysis_history.json"


def _init_db(con: sqlite3.Connection) -> None:
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS history (
            id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            language TEXT,
            bug_count INTEGER NOT NULL DEFAULT 0,
            critical_count INTEGER NOT NULL DEFAULT 0,
            warning_count INTEGER NOT NULL DEFAULT 0,
            info_count INTEGER NOT NULL DEFAULT 0,
            llm_used INTEGER NOT NULL DEFAULT 0,
            ollama_available INTEGER NOT NULL DEFAULT 0,
            ollama_model TEXT,
            code_preview TEXT,
            repo_owner TEXT,
            repo_name TEXT,
            file_count INTEGER,
            issue_summaries TEXT NOT NULL DEFAULT '[]'
        )
        """
    )
    con.execute("CREATE INDEX IF NOT EXISTS idx_history_created ON history(created_at)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_history_kind ON history(kind)")


def _migrate_json(con: sqlite3.Connection) -> None:
    n = con.execute("SELECT COUNT(*) FROM history").fetchone()[0]
    if n > 0:
        return
    p = _legacy_json_path()
    if not p.is_file():
        return
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            return
        for row in data:
            if not isinstance(row, dict) or not row.get("id"):
                continue
            summaries = json.dumps(row.get("issue_summaries") or [])
            con.execute(
                """INSERT OR IGNORE INTO history VALUES (
                    ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                )""",
                (
                    str(row["id"]),
                    str(row.get("created_at") or ""),
                    str(row.get("kind") or "code"),
                    str(row.get("title") or ""),
                    row.get("language"),
                    int(row.get("bug_count") or 0),
                    int(row.get("critical_count") or 0),
                    int(row.get("warning_count") or 0),
                    int(row.get("info_count") or 0),
                    1 if row.get("llm_used") else 0,
                    1 if row.get("ollama_available") else 0,
                    row.get("ollama_model"),
                    row.get("code_preview"),
                    row.get("repo_owner"),
                    row.get("repo_name"),
                    row.get("file_count"),
                    summaries,
                ),
            )
        con.commit()
        logger.info("Migrated history from %s", p.name)
    except Exception as e:
        logger.warning("History JSON migration failed: %s", e)


def _row_to_entry(r: sqlite3.Row) -> HistoryEntry:
    d = dict(r)
    d["llm_used"] = bool(d["llm_used"])
    d["ollama_available"] = bool(d["ollama_available"])
    try:
        d["issue_summaries"] = json.loads(d.get("issue_summaries") or "[]")
    except json.JSONDecodeError:
        d["issue_summaries"] = []
    return HistoryEntry.model_validate(d)


def _with_conn():
    con = sqlite3.connect(str(_db_path()), check_same_thread=False)
    con.row_factory = sqlite3.Row
    _init_db(con)
    _migrate_json(con)
    return con


def _trim_overflow(con: sqlite3.Connection) -> None:
    ids = con.execute(
        "SELECT id FROM history ORDER BY created_at DESC LIMIT ?",
        (_MAX_ENTRIES,),
    ).fetchall()
    keep = {row[0] for row in ids}
    if not keep:
        return
    placeholders = ",".join("?" * len(keep))
    con.execute(f"DELETE FROM history WHERE id NOT IN ({placeholders})", tuple(keep))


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


def list_entries(
    *,
    limit: int = 100,
    offset: int = 0,
    kind: str | None = None,
    q: str | None = None,
) -> list[HistoryEntry]:
    wheres = ["1=1"]
    params: list = []
    if kind and kind.strip():
        wheres.append("kind = ?")
        params.append(kind.strip())
    if q and q.strip():
        qq = f"%{q.strip()}%"
        wheres.append(
            "(title LIKE ? OR IFNULL(code_preview,'') LIKE ? OR IFNULL(repo_owner,'') LIKE ? OR IFNULL(repo_name,'') LIKE ? OR id LIKE ?)"
        )
        params.extend([qq, qq, qq, qq, qq])
    where_sql = " AND ".join(wheres)
    sql = f"SELECT * FROM history WHERE {where_sql} ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    with _LOCK:
        con = _with_conn()
        try:
            rows = con.execute(sql, params).fetchall()
        finally:
            con.close()
    out: list[HistoryEntry] = []
    for row in rows:
        try:
            out.append(_row_to_entry(row))
        except Exception:
            continue
    return out


def count_entries(*, kind: str | None = None, q: str | None = None) -> int:
    wheres = ["1=1"]
    params: list = []
    if kind and kind.strip():
        wheres.append("kind = ?")
        params.append(kind.strip())
    if q and q.strip():
        qq = f"%{q.strip()}%"
        wheres.append(
            "(title LIKE ? OR IFNULL(code_preview,'') LIKE ? OR IFNULL(repo_owner,'') LIKE ? OR IFNULL(repo_name,'') LIKE ? OR id LIKE ?)"
        )
        params.extend([qq, qq, qq, qq, qq])
    where_sql = " AND ".join(wheres)
    with _LOCK:
        con = _with_conn()
        try:
            row = con.execute(f"SELECT COUNT(*) FROM history WHERE {where_sql}", params).fetchone()
        finally:
            con.close()
    return int(row[0]) if row else 0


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
    _insert_entry(entry)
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
    _insert_entry(entry)
    return entry


def _insert_entry(entry: HistoryEntry) -> None:
    d = entry.model_dump(mode="json")
    summaries = json.dumps(d.get("issue_summaries") or [])
    with _LOCK:
        con = _with_conn()
        try:
            con.execute(
                """INSERT INTO history VALUES (
                    ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                )""",
                (
                    d["id"],
                    d["created_at"],
                    d["kind"],
                    d["title"],
                    d.get("language"),
                    int(d["bug_count"]),
                    int(d["critical_count"]),
                    int(d["warning_count"]),
                    int(d["info_count"]),
                    1 if d["llm_used"] else 0,
                    1 if d["ollama_available"] else 0,
                    d.get("ollama_model"),
                    d.get("code_preview"),
                    d.get("repo_owner"),
                    d.get("repo_name"),
                    d.get("file_count"),
                    summaries,
                ),
            )
            _trim_overflow(con)
            con.commit()
        except Exception as e:
            logger.warning("Failed to insert history: %s", e)
        finally:
            con.close()


def delete_entry(entry_id: str) -> bool:
    with _LOCK:
        con = _with_conn()
        try:
            cur = con.execute("DELETE FROM history WHERE id = ?", (entry_id,))
            con.commit()
            return cur.rowcount > 0
        finally:
            con.close()


def clear_all() -> int:
    with _LOCK:
        con = _with_conn()
        try:
            n = con.execute("SELECT COUNT(*) FROM history").fetchone()[0]
            con.execute("DELETE FROM history")
            con.commit()
            return int(n)
        finally:
            con.close()


def storage_filename() -> str:
    return f"data/{_DB_NAME}"
