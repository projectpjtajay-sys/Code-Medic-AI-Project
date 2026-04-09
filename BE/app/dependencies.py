"""
FastAPI dependencies.

Data flow: routes receive HTTP → inject settings / shared services here if needed.
For this demo, agents are stateless; we only expose settings for testing.
"""

from functools import lru_cache

from app.config import Settings, settings


@lru_cache
def get_settings() -> Settings:
    return settings
