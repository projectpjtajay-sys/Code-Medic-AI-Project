import { CommonModule } from '@angular/common';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit } from '@angular/core';
import { finalize } from 'rxjs/operators';

import type { HistoryEntryDto, HistoryListResponse } from '../models/analysis.models';
import { ToastService } from '../services/toast.service';

@Component({
  selector: 'app-history',
  imports: [CommonModule],
  templateUrl: './history.component.html',
  styleUrl: './history.component.css',
})
export class HistoryComponent implements OnInit {
  entries: HistoryEntryDto[] = [];
  total = 0;
  loading = false;
  clearing = false;
  expandedId: string | null = null;

  constructor(
    private readonly http: HttpClient,
    private readonly toast: ToastService
  ) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.http
      .get<HistoryListResponse>('/history?limit=200')
      .pipe(finalize(() => (this.loading = false)))
      .subscribe({
        next: (r) => {
          this.entries = r.entries;
          this.total = r.total;
        },
        error: (e) => this.err(e, 'Could not load history'),
      });
  }

  toggle(id: string): void {
    this.expandedId = this.expandedId === id ? null : id;
  }

  deleteOne(id: string, ev: Event): void {
    ev.stopPropagation();
    this.http.delete<{ ok: boolean }>(`/history/${encodeURIComponent(id)}`).subscribe({
      next: () => {
        this.toast.show('History entry removed.');
        this.load();
      },
      error: (e) => this.err(e, 'Delete failed'),
    });
  }

  clearAll(): void {
    if (!this.total || this.clearing) return;
    if (!confirm(`Remove all ${this.total} history entries?`)) return;
    this.clearing = true;
    this.http
      .delete<{ removed: number }>('/history')
      .pipe(finalize(() => (this.clearing = false)))
      .subscribe({
        next: (r) => {
          this.toast.show(`Cleared ${r.removed} entries.`);
          this.load();
        },
        error: (e) => this.err(e, 'Clear failed'),
      });
  }

  formatWhen(iso: string): string {
    try {
      const d = new Date(iso);
      return d.toLocaleString();
    } catch {
      return iso;
    }
  }

  private err(e: unknown, fallback: string): void {
    if (e instanceof HttpErrorResponse) {
      const d = e.error?.detail ?? e.message;
      this.toast.show(typeof d === 'string' ? d : fallback);
    } else {
      this.toast.show(fallback);
    }
  }
}
