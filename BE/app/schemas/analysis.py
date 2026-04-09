"""Pydantic schemas for analyze endpoints (request/response contracts)."""

from typing import Any

from pydantic import BaseModel, Field


class BugReport(BaseModel):
    """Single detected issue (syntax, smell, security, or LLM finding)."""

    line: int | None = Field(None, description="1-based line number when known")
    description: str
    category: str = Field(..., description="syntax | logic | smell | security | llm")
    severity: str = Field("medium", description="low | medium | high")


class CodeStructure(BaseModel):
    """Lightweight structural summary from the Code Analyzer agent."""

    language: str
    functions: list[str] = Field(default_factory=list)
    classes: list[str] = Field(default_factory=list)
    variables_top_level: list[str] = Field(default_factory=list)
    parse_ok: bool = True
    parse_error: str | None = None
    raw_notes: list[str] = Field(default_factory=list)


class AnalyzeCodeRequest(BaseModel):
    code: str = Field(..., min_length=1, description="Source code to analyze")
    language: str | None = Field(
        None,
        description="python | javascript — if omitted, auto-detect",
    )


class AnalyzeCodeResponse(BaseModel):
    """Combined pipeline output for raw code."""

    structure: CodeStructure
    bugs: list[BugReport]
    original_code: str
    fixed_code: str
    explanation: str
    llm_used: bool
    ollama_model: str | None = None
    # True if Ollama /api/tags succeeded and a configured model family is installed (llama3, mistral, etc.).
    ollama_available: bool = False


class GitHubFileResult(BaseModel):
    path: str
    structure: CodeStructure
    bugs: list[BugReport]
    original_code: str
    fixed_code: str
    explanation: str
    llm_used: bool


class AnalyzeGitHubRequest(BaseModel):
    repo_url: str = Field(
        ...,
        description="GitHub repo URL, e.g. https://github.com/owner/name",
    )


class AnalyzeGitHubResponse(BaseModel):
    owner: str
    repo: str
    files: list[GitHubFileResult]
    errors: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)
    ollama_available: bool = False
