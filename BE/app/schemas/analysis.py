"""Pydantic schemas for analyze endpoints (request/response contracts)."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class BugReport(BaseModel):
    """Single detected issue (syntax, smell, security, or LLM finding)."""

    line: int | None = Field(None, description="1-based line number when known")
    description: str
    category: str = Field(..., description="syntax | logic | smell | security | llm")
    severity: str = Field("medium", description="low | medium | high")
    rule_id: str | None = Field(
        None,
        description="Stable rule id for SARIF / policies, e.g. python/bare-except",
    )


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
        description=(
            "Optional: python, javascript, java, c, cpp, html, react, angular — "
            "if omitted, auto-detect"
        ),
    )
    min_severity: Literal["low", "medium", "high", "critical"] | None = Field(
        None,
        description="Drop findings below this severity (after detection)",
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
    branch: str | None = Field(None, description="Git branch or tag (default: repo default)")
    path_prefix: str | None = Field(
        None,
        description="Only analyze paths starting with this prefix (e.g. src/requests/)",
    )
    include_globs: list[str] | None = Field(
        None,
        max_length=24,
        description="Optional fnmatch patterns; file path must match at least one if set",
    )
    min_severity: Literal["low", "medium", "high", "critical"] | None = None


class AnalyzeGitHubResponse(BaseModel):
    owner: str
    repo: str
    files: list[GitHubFileResult]
    errors: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)
    ollama_available: bool = False


class AnalyzeDiffRequest(BaseModel):
    """PR-style: analyze only findings that fall on changed lines in `head_code`."""

    base_code: str = Field(..., description="Previous revision")
    head_code: str = Field(..., min_length=1, description="New revision to analyze")
    language: str | None = Field(
        None,
        description="python | javascript | java | c | cpp | html | react | angular | null for auto",
    )
    path_hint: str | None = Field(None, description="Virtual path for SARIF / display only")
    min_severity: Literal["low", "medium", "high", "critical"] | None = None


class AnalyzeDiffResponse(BaseModel):
    structure: CodeStructure
    bugs: list[BugReport]
    bugs_before_diff_filter: int = Field(
        0, description="Count of issues on full head before restricting to diff lines"
    )
    changed_lines_in_head: int = Field(0, description="Approximate head lines touched vs base")
    original_code: str
    fixed_code: str
    explanation: str
    llm_used: bool
    ollama_model: str | None = None
    ollama_available: bool = False


class GitHubAsyncJobResponse(BaseModel):
    job_id: str
    status: Literal["queued"] = "queued"
    poll_url: str = Field(..., description="GET this path for status and result")


class JobStatusResponse(BaseModel):
    job_id: str
    status: Literal["queued", "running", "completed", "failed"]
    error: str | None = None
    result: AnalyzeGitHubResponse | None = None


class SarifExportRequest(BaseModel):
    """Pass the JSON body from a prior /analyze/code or full /analyze/github response."""

    source: Literal["code", "github"]
    code_payload: AnalyzeCodeResponse | None = None
    github_payload: AnalyzeGitHubResponse | None = None
    artifact_uri: str | None = Field(
        None,
        description="For source=code: URI in SARIF (default snippet)",
    )
