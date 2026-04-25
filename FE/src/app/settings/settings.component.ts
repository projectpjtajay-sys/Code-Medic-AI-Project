import { CommonModule } from '@angular/common';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { forkJoin, of } from 'rxjs';
import { catchError, finalize } from 'rxjs/operators';

import type { LanguageHintOption, ServerPublicConfig, UserPreferencesDto } from '../models/analysis.models';
import { PreferencesService } from '../services/preferences.service';
import { ToastService } from '../services/toast.service';

@Component({
  selector: 'app-settings',
  imports: [CommonModule, FormsModule],
  templateUrl: './settings.component.html',
  styleUrl: './settings.component.css',
})
export class SettingsComponent implements OnInit {
  loading = true;
  saving = false;
  server: ServerPublicConfig | null = null;
  serverError: string | null = null;

  defaultLanguageHint: LanguageHintOption = 'auto';
  showToastOnComplete = true;
  defaultRepoUrl = '';

  constructor(
    private readonly http: HttpClient,
    private readonly toast: ToastService,
    private readonly prefs: PreferencesService
  ) {}

  ngOnInit(): void {
    this.loading = true;
    forkJoin({
      server: this.http.get<ServerPublicConfig>('/settings/server').pipe(
        catchError((e: HttpErrorResponse) => {
          this.serverError = e.error?.detail ?? e.message ?? 'Could not load server config';
          return of(null);
        })
      ),
      user: this.http.get<UserPreferencesDto>('/settings/preferences').pipe(
        catchError(() => of(null as UserPreferencesDto | null))
      ),
    })
      .pipe(finalize(() => (this.loading = false)))
      .subscribe(({ server, user }) => {
        this.server = server;
        const u = user ?? (this.prefs.loadCached() as Partial<UserPreferencesDto>);
        if (u?.default_language_hint) this.defaultLanguageHint = u.default_language_hint;
        if (typeof u?.show_toast_on_analysis_complete === 'boolean') {
          this.showToastOnComplete = u.show_toast_on_analysis_complete;
        }
        if (u?.default_repo_url) this.defaultRepoUrl = u.default_repo_url;
        else this.defaultRepoUrl = 'https://github.com/psf/requests';
      });
  }

  save(): void {
    this.saving = true;
    const body: Partial<UserPreferencesDto> = {
      default_language_hint: this.defaultLanguageHint,
      show_toast_on_analysis_complete: this.showToastOnComplete,
      default_repo_url: this.defaultRepoUrl.trim() || 'https://github.com/psf/requests',
    };
    this.prefs
      .saveToServer(body)
      .pipe(finalize(() => (this.saving = false)))
      .subscribe({
        next: () => this.toast.show('Settings saved on server and in this browser.'),
        error: (e: HttpErrorResponse) => {
          const d = e.error?.detail ?? e.message;
          this.toast.show(typeof d === 'string' ? d : 'Save failed');
        },
      });
  }
}
