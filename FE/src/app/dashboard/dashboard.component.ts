import { CommonModule } from '@angular/common';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Component, ElementRef, OnDestroy, OnInit, ViewChild } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { EMPTY, throwError } from 'rxjs';
import { catchError, finalize, timeout } from 'rxjs/operators';

import type {
  AnalyzeCodeResponse,
  AnalyzeDiffResponse,
  AnalyzeGitHubResponse,
  BugReport,
  GitHubAsyncJobResponse,
  GitHubFileResult,
  JobStatusResponse,
  LanguageHintOption,
  SeverityFloor,
  UserPreferencesDto,
} from '../models/analysis.models';
import { PreferencesService } from '../services/preferences.service';
import { ToastService } from '../services/toast.service';

@Component({
  selector: 'app-dashboard',
  imports: [CommonModule, FormsModule],
  templateUrl: './dashboard.component.html',
  styleUrl: './dashboard.component.css',
})
export class DashboardComponent implements OnInit, OnDestroy {
  @ViewChild('inputGutterEl') private inputGutterEl?: ElementRef<HTMLDivElement>;
  @ViewChild('codeTextareaEl') private codeTextareaEl?: ElementRef<HTMLTextAreaElement>;

  private inputScrollSync = false;

  title = 'CodeMedic AI';

  sampleCode =
    'import sys\n\n' +
    'def divide(a, b):\n' +
    '    try:\n' +
    '        return a / b\n' +
    '    except:\n' +
    '        return None\n\n' +
    'if __name__ == "__main__":\n' +
    '    print(divide(10, 0))\n';

  codeInput = this.sampleCode;
  languageHint: LanguageHintOption = 'auto';
  repoUrl = 'https://github.com/psf/requests';
  githubBranch = '';
  githubPathPrefix = '';
  // Comma-separated fnmatch patterns (e.g. *.py, src/lib/*.ts).
  githubGlobsStr = '';
  githubMinSeverity: '' | SeverityFloor = '';
  githubAsync = false;

  codeMinSeverity: '' | SeverityFloor = '';

  diffBase = '';
  diffHead = '';
  diffResult: AnalyzeDiffResponse | null = null;
  loadingDiff = false;

  loadingCode = false;
  loadingGithub = false;

  codeResult: AnalyzeCodeResponse | null = null;
  githubResult: AnalyzeGitHubResponse | null = null;

  expandedPaths = new Set<string>();

  private userPrefs: UserPreferencesDto | null = null;
  private githubPollTimer: ReturnType<typeof setInterval> | null = null;

  private static readonly OLLAMA_HINT_KEY = 'codemedic_ollama_unavailable_hint_shown';

  constructor(
    private readonly http: HttpClient,
    private readonly toast: ToastService,
    private readonly prefs: PreferencesService
  ) {}

  ngOnInit(): void {
    const c = this.prefs.loadCached();
    if (c.default_language_hint) this.languageHint = c.default_language_hint;
    if (c.default_repo_url) this.repoUrl = c.default_repo_url;
    this.prefs.fetchFromServer().subscribe({
      next: (p) => {
        this.userPrefs = p;
        if (p.default_language_hint) this.languageHint = p.default_language_hint;
        if (p.default_repo_url) this.repoUrl = p.default_repo_url;
      },
      error: () => {
        /* offline or API down — cached values already applied */
      },
    });
  }

  ngOnDestroy(): void {
    this.stopGithubPoll();
  }

  private stopGithubPoll(): void {
    if (this.githubPollTimer != null) {
      clearInterval(this.githubPollTimer);
      this.githubPollTimer = null;
    }
  }

  private maybeShowOllamaUnavailableHint(available: boolean | undefined): void {
    if (available !== false) return;
    try {
      if (sessionStorage.getItem(DashboardComponent.OLLAMA_HINT_KEY)) return;
      sessionStorage.setItem(DashboardComponent.OLLAMA_HINT_KEY, '1');
    } catch {
      /* private mode */
    }
    this.toast.show(
      'Local LLM unavailable (start Ollama and run: ollama pull llama3). Using rule-based analysis.'
    );
  }

  private apiError(err: unknown, fallback: string): void {
    if (err instanceof HttpErrorResponse) {
      const d = err.error?.detail ?? err.message;
      this.toast.show(typeof d === 'string' ? d : JSON.stringify(d) ?? fallback);
    } else {
      this.toast.show(fallback);
    }
  }

  analyzeCode(): void {
    this.loadingCode = true;
    this.codeResult = null;
    const body = {
      code: this.codeInput,
      language: this.languageHint === 'auto' ? null : this.languageHint,
      min_severity: this.codeMinSeverity || null,
    };
    this.http
      .post<AnalyzeCodeResponse>('/analyze/code', body)
      .pipe(
        timeout(180000),
        catchError((err: unknown) => {
          const name =
            err && typeof err === 'object' && 'name' in err
              ? String((err as { name: string }).name)
              : '';
          if (name === 'TimeoutError') {
            this.toast.show(
              'Timed out (3 min). Ollama may be slow or overloaded. Stop Ollama for fast rule-only analysis, or shorten the code.'
            );
            return EMPTY;
          }
          return throwError(() => err);
        }),
        finalize(() => {
          this.loadingCode = false;
        })
      )
      .subscribe({
        next: (res) => {
          this.codeResult = res;
          this.maybeShowOllamaUnavailableHint(res.ollama_available);
          if (this.userPrefs?.show_toast_on_analysis_complete !== false) {
            this.toast.show('Analysis complete. Entry saved to Analysis History.');
          }
        },
        error: (e) => this.apiError(e, 'Code analysis failed'),
      });
  }

  private githubRequestBody(): Record<string, unknown> {
    const globs = this.githubGlobsStr
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    return {
      repo_url: this.repoUrl.trim(),
      branch: this.githubBranch.trim() || null,
      path_prefix: this.githubPathPrefix.trim() || null,
      include_globs: globs.length ? globs : null,
      min_severity: this.githubMinSeverity || null,
    };
  }

  analyzeGithub(): void {
    this.githubResult = null;
    this.expandedPaths.clear();
    this.stopGithubPoll();

    if (this.githubAsync) {
      this.loadingGithub = true;
      this.http.post<GitHubAsyncJobResponse>('/analyze/github/async', this.githubRequestBody()).subscribe({
        next: (j) => {
          this.toast.show('Background job started — polling for results…');
          this.pollGithubJob(j.job_id);
        },
        error: (e) => {
          this.loadingGithub = false;
          this.apiError(e, 'GitHub async job failed to start');
        },
      });
      return;
    }

    this.loadingGithub = true;
    this.http
      .post<AnalyzeGitHubResponse>('/analyze/github', this.githubRequestBody())
      .pipe(
        timeout(600000),
        catchError((err: unknown) => {
          const name =
            err && typeof err === 'object' && 'name' in err
              ? String((err as { name: string }).name)
              : '';
          if (name === 'TimeoutError') {
            this.toast.show(
              'GitHub analysis timed out (10 min). Try async mode, a path prefix, or disable Ollama.'
            );
            return EMPTY;
          }
          return throwError(() => err);
        }),
        finalize(() => {
          this.loadingGithub = false;
        })
      )
      .subscribe({
        next: (res) => {
          this.onGithubResult(res);
        },
        error: (e) => this.apiError(e, 'GitHub analysis failed'),
      });
  }

  private pollGithubJob(jobId: string): void {
    const tick = (): void => {
      this.http.get<JobStatusResponse>(`/jobs/${encodeURIComponent(jobId)}`).subscribe({
        next: (st) => {
          if (st.status === 'completed' && st.result) {
            this.stopGithubPoll();
            this.loadingGithub = false;
            this.onGithubResult(st.result);
            this.toast.show('Repository analysis complete (async).');
          } else if (st.status === 'failed') {
            this.stopGithubPoll();
            this.loadingGithub = false;
            this.toast.show(st.error || 'GitHub job failed');
          }
        },
        error: (e) => {
          this.stopGithubPoll();
          this.loadingGithub = false;
          this.apiError(e, 'Job poll failed');
        },
      });
    };
    tick();
    this.githubPollTimer = setInterval(tick, 1600);
  }

  private onGithubResult(res: AnalyzeGitHubResponse): void {
    this.githubResult = res;
    this.maybeShowOllamaUnavailableHint(res.ollama_available);
    if (res.errors?.length) {
      this.toast.show(res.errors.join(' '));
    }
    if (res.files?.length && this.userPrefs?.show_toast_on_analysis_complete !== false) {
      this.toast.show('Repository analysis complete. Summary saved to Analysis History.');
    }
  }

  analyzeDiff(): void {
    const head = (this.diffHead || '').trim();
    if (!head) {
      this.toast.show('Paste the new version (head) code first.');
      return;
    }
    this.loadingDiff = true;
    this.diffResult = null;
    this.http
      .post<AnalyzeDiffResponse>('/analyze/diff', {
        base_code: this.diffBase,
        head_code: head,
        language: this.languageHint === 'auto' ? null : this.languageHint,
        min_severity: this.codeMinSeverity || null,
      })
      .pipe(
        timeout(180000),
        finalize(() => {
          this.loadingDiff = false;
        })
      )
      .subscribe({
        next: (r) => {
          this.diffResult = r;
          this.maybeShowOllamaUnavailableHint(r.ollama_available);
          this.toast.show(
            `Diff analysis: ${r.bugs.length} issue(s) on changed lines (${r.bugs_before_diff_filter} before filter).`
          );
        },
        error: (e) => this.apiError(e, 'Diff analysis failed'),
      });
  }

  downloadSarifCode(): void {
    if (!this.codeResult) return;
    this.http
      .post<Record<string, unknown>>('/export/sarif', {
        source: 'code',
        code_payload: this.codeResult,
        artifact_uri: 'snippet',
      })
      .subscribe({
        next: (doc) => this._downloadJson(doc, 'codemedic-snippet.sarif.json'),
        error: (e) => this.apiError(e, 'SARIF export failed'),
      });
  }

  downloadSarifGithub(): void {
    if (!this.githubResult) return;
    this.http
      .post<Record<string, unknown>>('/export/sarif', {
        source: 'github',
        github_payload: this.githubResult,
      })
      .subscribe({
        next: (doc) =>
          this._downloadJson(doc, `codemedic-${this.githubResult!.owner}-${this.githubResult!.repo}.sarif.json`),
        error: (e) => this.apiError(e, 'SARIF export failed'),
      });
  }

  private _downloadJson(doc: Record<string, unknown>, filename: string): void {
    const blob = new Blob([JSON.stringify(doc, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
    this.toast.show(`Downloaded ${filename}`);
  }

  toggleFile(path: string): void {
    if (this.expandedPaths.has(path)) this.expandedPaths.delete(path);
    else this.expandedPaths.add(path);
    this.expandedPaths = new Set(this.expandedPaths);
  }

  isExpanded(path: string): boolean {
    return this.expandedPaths.has(path);
  }

  /** True when GitHub analysis left the file unchanged (typical for clean library files). */
  githubUnchanged(f: GitHubFileResult): boolean {
    return (f.original_code ?? '').trim() === (f.fixed_code ?? '').trim();
  }

  get severityCounts(): { critical: number; warning: number; info: number } {
    const bugs = this.codeResult?.bugs ?? [];
    let critical = 0;
    let warning = 0;
    let info = 0;
    for (const b of bugs) {
      const s = (b.severity || '').toLowerCase();
      if (s.includes('critical') || s.includes('error') || s.includes('high')) critical++;
      else if (s.includes('warn') || s.includes('medium')) warning++;
      else info++;
    }
    return { critical, warning, info };
  }

  get pipelineSteps(): { id: string; label: string; state: 'pending' | 'done' | 'active' }[] {
    const hasResult = !!this.codeResult;
    if (this.loadingCode) {
      return [
        { id: 'a', label: 'Analyze', state: 'done' },
        { id: 'd', label: 'Detect', state: 'done' },
        { id: 'f', label: 'Fix', state: 'active' },
        { id: 'e', label: 'Explain', state: 'pending' },
      ];
    }
    if (hasResult) {
      return [
        { id: 'a', label: 'Analyze', state: 'done' },
        { id: 'd', label: 'Detect', state: 'done' },
        { id: 'f', label: 'Fix', state: 'done' },
        { id: 'e', label: 'Explain', state: 'done' },
      ];
    }
    return [
      { id: 'a', label: 'Analyze', state: 'pending' },
      { id: 'd', label: 'Detect', state: 'pending' },
      { id: 'f', label: 'Fix', state: 'pending' },
      { id: 'e', label: 'Explain', state: 'pending' },
    ];
  }

  get sourceHint(): string {
    if (this.languageHint === 'auto') {
      return 'Auto-detect (Python, JS/TS, Java, C/C++, HTML, React, Angular).';
    }
    const labels: Record<Exclude<LanguageHintOption, 'auto'>, string> = {
      python: 'Python',
      javascript: 'JavaScript',
      java: 'Java',
      c: 'C',
      cpp: 'C++',
      html: 'HTML',
      react: 'React (TS/JS)',
      angular: 'Angular',
    };
    return `Source: ${labels[this.languageHint]}.`;
  }

  get engineActiveLabel(): string {
    const r = this.codeResult;
    if (r?.llm_used && r?.ollama_model) {
      const name = r.ollama_model.includes('llama') ? 'Llama 3 (Ollama)' : r.ollama_model;
      return `Engine: ${name} active`;
    }
    if (r?.llm_used) {
      return 'Engine: LLM active';
    }
    return 'Engine: Rules fallback';
  }

  get footerEngineLine(): string {
    const r = this.codeResult;
    if (r?.llm_used && r?.ollama_model) {
      const name = r.ollama_model.includes('llama') ? 'Llama 3 (Ollama)' : r.ollama_model;
      return `Engine: ${name}`;
    }
    if (r && !r.llm_used) {
      return 'Engine: Rules fallback';
    }
    return this.codeResult?.ollama_available ? 'Engine: Llama 3 (Ollama)' : 'Engine: Rules fallback';
  }

  get footerStatusPercent(): string {
    if (this.loadingCode) {
      return '…';
    }
    if (this.codeResult?.ollama_available === false) {
      return '—';
    }
    const base = this.codeResult?.ollama_available ? 62 : 40;
    const jitter = (this.codeInput?.length ?? 0) % 18;
    return `${base + jitter} %`;
  }

  get activeFileLabel(): string {
    const lang = this.codeResult?.structure?.language ?? (this.languageHint === 'auto' ? 'auto' : this.languageHint);
    return `Active file: /snippet/${lang}`;
  }

  get explanationSegments(): string[] {
    const t = this.codeResult?.explanation?.trim();
    if (!t) return [];
    const parts = t.split(/\n+/).map((l) => l.replace(/^[-•*]\s*/, '').trim());
    return parts.filter(Boolean);
  }

  formatIssueLine(b: BugReport): string {
    const sev = (b.severity || 'info').toUpperCase();
    const line = b.line != null ? ` (Line ${b.line})` : '';
    const rid = b.rule_id ? ` [${b.rule_id}]` : '';
    return `[${sev}]${rid} ${b.description}${line}`;
  }

  diffLinesWithChangeFlag(which: 'original' | 'fixed'): { n: number; text: string; changed: boolean }[] {
    if (!this.diffResult) {
      return [];
    }
    const orig = this.diffResult.original_code.split('\n');
    const fix = this.diffResult.fixed_code.split('\n');
    const max = Math.max(orig.length, fix.length);
    const out: { n: number; text: string; changed: boolean }[] = [];
    for (let i = 0; i < max; i++) {
      const o = orig[i] ?? '';
      const f = fix[i] ?? '';
      const changed = o !== f;
      out.push(which === 'original' ? { n: i + 1, text: o, changed } : { n: i + 1, text: f, changed });
    }
    return out;
  }

  get diffExplanationSegments(): string[] {
    const t = this.diffResult?.explanation?.trim();
    if (!t) return [];
    return t
      .split(/\n+/)
      .map((l) => l.replace(/^[-•*]\s*/, '').trim())
      .filter(Boolean);
  }

  get diffSeverityCounts(): { critical: number; warning: number; info: number } {
    const bugs = this.diffResult?.bugs ?? [];
    let critical = 0;
    let warning = 0;
    let info = 0;
    for (const b of bugs) {
      const s = (b.severity || '').toLowerCase();
      if (s.includes('critical') || s.includes('error') || s.includes('high')) critical++;
      else if (s.includes('warn') || s.includes('medium')) warning++;
      else info++;
    }
    return { critical, warning, info };
  }

  codeLinesWithChangeFlag(which: 'original' | 'fixed'): { n: number; text: string; changed: boolean }[] {
    if (!this.codeResult) {
      return [];
    }
    const orig = this.codeResult.original_code.split('\n');
    const fix = this.codeResult.fixed_code.split('\n');
    const max = Math.max(orig.length, fix.length);
    const out: { n: number; text: string; changed: boolean }[] = [];
    for (let i = 0; i < max; i++) {
      const o = orig[i] ?? '';
      const f = fix[i] ?? '';
      const changed = o !== f;
      if (which === 'original') {
        out.push({ n: i + 1, text: o, changed });
      } else {
        out.push({ n: i + 1, text: f, changed });
      }
    }
    return out;
  }

  inputLineNumbers(): number[] {
    const n = (this.codeInput || '').split('\n').length;
    return Array.from({ length: Math.max(n, 1) }, (_, i) => i + 1);
  }

  /** Keep line gutter scroll position in sync with the textarea (fixed-height editor). */
  onInputEditorScroll(source: 'gutter' | 'textarea'): void {
    const g = this.inputGutterEl?.nativeElement;
    const t = this.codeTextareaEl?.nativeElement;
    if (!g || !t || this.inputScrollSync) {
      return;
    }
    this.inputScrollSync = true;
    if (source === 'gutter') {
      t.scrollTop = g.scrollTop;
    } else {
      g.scrollTop = t.scrollTop;
    }
    requestAnimationFrame(() => {
      this.inputScrollSync = false;
    });
  }

  async copyFixedCode(): Promise<void> {
    const t = this.codeResult?.fixed_code;
    if (!t) return;
    try {
      await navigator.clipboard.writeText(t);
      this.toast.show('Suggested fix copied to clipboard.');
    } catch {
      this.toast.show('Could not copy to clipboard.');
    }
  }

  applyFix(): void {
    if (!this.codeResult?.fixed_code) return;
    this.codeInput = this.codeResult.fixed_code;
    this.toast.show('Applied suggested fix to the editor.');
  }

  severityTone(sev: string): 'critical' | 'warning' | 'info' {
    const s = (sev || '').toLowerCase();
    if (s.includes('critical') || s.includes('error') || s.includes('high')) {
      return 'critical';
    }
    if (s.includes('warn') || s.includes('medium')) {
      return 'warning';
    }
    return 'info';
  }
}
