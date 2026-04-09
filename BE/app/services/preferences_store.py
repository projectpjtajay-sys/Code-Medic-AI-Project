"""Server-side JSON preferences (BE/data/user_preferences.json)."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

from app.schemas.preferences import UserPreferences, UserPreferencesUpdate

logger = logging.getLogger(__name__)

_LOCK = threading.Lock()


def _path() -> Path:
    base = Path(__file__).resolve().parents[2] / "data"
    base.mkdir(parents=True, exist_ok=True)
    return base / "user_preferences.json"


def load_preferences() -> UserPreferences:
    with _LOCK:
        p = _path()
        if not p.is_file():
            return UserPreferences()
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return UserPreferences.model_validate(raw)
        except Exception as e:
            logger.warning("Invalid preferences file, using defaults: %s", e)
        return UserPreferences()


def save_preferences(update: UserPreferencesUpdate) -> UserPreferences:
    with _LOCK:
        p = _path()
        current = UserPreferences()
        if p.is_file():
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    current = UserPreferences.model_validate(raw)
            except Exception as e:
                logger.warning("Invalid preferences while saving: %s", e)
        data = current.model_dump()
        data.update(update.model_dump(exclude_unset=True))
        merged = UserPreferences.model_validate(data)
        p.write_text(json.dumps(merged.model_dump(mode="json"), indent=2), encoding="utf-8")
    return merged
