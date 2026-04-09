/** Mirrors FastAPI analysis schemas. */

export interface BugReport {
  line: number | null;
  description: string;
  category: string;
  severity: string;
}

export interface CodeStructure {
  language: string;
  functions: string[];
  classes: string[];
  variables_top_level: string[];
  parse_ok: boolean;
  parse_error?: string | null;
  raw_notes: string[];
}

export interface AnalyzeCodeResponse {
  structure: CodeStructure;
  bugs: BugReport[];
  original_code: string;
  fixed_code: string;
  explanation: string;
  llm_used: boolean;
  ollama_model?: string | null;
  ollama_available?: boolean;
}

export interface GitHubFileResult {
  path: string;
  structure: CodeStructure;
  bugs: BugReport[];
  original_code: string;
  fixed_code: string;
  explanation: string;
  llm_used: boolean;
}

export interface AnalyzeGitHubResponse {
  owner: string;
  repo: string;
  files: GitHubFileResult[];
  errors: string[];
  meta: Record<string, unknown>;
  ollama_available?: boolean;
}

export interface HistoryEntryDto {
  id: string;
  created_at: string;
  kind: 'code' | 'github';
  title: string;
  language: string | null;
  bug_count: number;
  critical_count: number;
  warning_count: number;
  info_count: number;
  llm_used: boolean;
  ollama_available: boolean;
  ollama_model: string | null;
  code_preview: string | null;
  repo_owner: string | null;
  repo_name: string | null;
  file_count: number | null;
  issue_summaries: string[];
}

export interface HistoryListResponse {
  entries: HistoryEntryDto[];
  total: number;
}

export interface ServerPublicConfig {
  ollama_base_url: string;
  ollama_model: string;
  ollama_fallback_model: string;
  ollama_timeout_sec: number;
  github_max_files: number;
  github_request_timeout_sec: number;
}

export interface UserPreferencesDto {
  default_language_hint: 'auto' | 'python' | 'javascript';
  show_toast_on_analysis_complete: boolean;
  default_repo_url: string;
}

export interface SystemStatusDto {
  app_name: string;
  app_version: string;
  python_version: string;
  ollama: {
    configured_base_url: string;
    reachable: boolean;
    configured_primary_model: string;
    configured_fallback_model: string;
    installed_models: string[];
    resolved_primary_tag: string | null;
    tags_http_ok: boolean;
    error_hint: string | null;
  };
  github: {
    max_files_per_repo: number;
    request_timeout_sec: number;
  };
  history: {
    entry_count: number;
    max_entries: number;
    storage_file: string;
  };
  llm_generate_timeout_sec: number;
  ollama_tags_timeout_sec: number;
}
