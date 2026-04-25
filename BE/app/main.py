"""
CodeMedic AI — FastAPI entrypoint.

Agent / data flow (high level):
  HTTP request
    → routers/analyze.py
    → services/pipeline.run_analysis
    → code_analyzer_agent → bug_detector_agent → fix_generator_agent → explanation_agent
    → unified JSON response → Angular dashboard
"""

from __future__ import annotations

import logging
import sys

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers.analyze import router as analyze_router
from app.routers.export_route import router as export_router
from app.routers.history import router as history_router
from app.routers.jobs import router as jobs_router
from app.routers.settings_route import router as settings_router
from app.routers.system import router as system_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="CodeMedic AI",
    description="Autonomous bug detection and repair (Ollama + rule-based fallback)",
    version=settings.app_version,
    docs_url="/docs",
    redoc_url="/redoc",
)

# Angular dev server / static hosting — permissive for classroom demos.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analyze_router)
app.include_router(history_router)
app.include_router(system_router)
app.include_router(settings_router)
app.include_router(jobs_router)
app.include_router(export_router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "code-medic-ai"}


@app.get("/")
def root():
    return {"message": "CodeMedic AI API", "docs": "/docs"}
