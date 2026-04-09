import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Observable, tap } from 'rxjs';

import type { UserPreferencesDto } from '../models/analysis.models';

const LS_KEY = 'codemedic_user_prefs';

@Injectable({ providedIn: 'root' })
export class PreferencesService {
  constructor(private readonly http: HttpClient) {}

  /** Cached merge of last server payload + localStorage (for instant dashboard paint). */
  loadCached(): Partial<UserPreferencesDto> {
    try {
      const raw = localStorage.getItem(LS_KEY);
      if (!raw) return {};
      const o = JSON.parse(raw) as unknown;
      if (o && typeof o === 'object') return o as Partial<UserPreferencesDto>;
    } catch {
      /* ignore */
    }
    return {};
  }

  private persistLocal(p: UserPreferencesDto): void {
    try {
      localStorage.setItem(LS_KEY, JSON.stringify(p));
    } catch {
      /* private mode */
    }
  }

  fetchFromServer(): Observable<UserPreferencesDto> {
    return this.http.get<UserPreferencesDto>('/settings/preferences').pipe(
      tap((p) => this.persistLocal(p))
    );
  }

  saveToServer(partial: Partial<UserPreferencesDto>): Observable<UserPreferencesDto> {
    return this.http.put<UserPreferencesDto>('/settings/preferences', partial).pipe(
      tap((p) => this.persistLocal(p))
    );
  }
}
