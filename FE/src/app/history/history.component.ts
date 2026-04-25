import { CommonModule } from '@angular/common';
import { HttpClient, HttpErrorResponse, HttpParams } from '@angular/common/http';
import { Component, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { finalize } from 'rxjs/operators';

import type { HistoryEntryDto, HistoryListResponse } from '../models/analysis.models';
import { ToastService } from '../services/toast.service';

@Component({
  selector: 'app-history',
  imports: [CommonModule, FormsModule],
  templateUrl: './history.component.html',
  styleUrl: './history.component.css',
})
export class HistoryComponent implements OnInit {
  entries: HistoryEntryDto[] = [];
  total = 0;
  limit = 50;
  offset = 0;
  searchQ = '';
  filterKind: '' | 'code' | 'github' = '';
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
    let p = new HttpParams().set('limit', String(this.limit)).set('offset', String(this.offset));
    const q = this.searchQ.trim();
    if (q) p = p.set('q', q);
    if (this.filterKind) p = p.set('kind', this.filterKind);
    this.http
      .get<HistoryListResponse>('/history', { params: p })
      .pipe(finalize(() => (this.loading = false)))
      .subscribe({
        next: (r) => {
          this.entries = r.entries;
          this.total = r.total;
        },
        error: (e) => this.err(e, 'Could not load history'),
      });
  }

  applyFilters(): void {
    this.offset = 0;
    this.load();
  }

  nextPage(): void {
    if (this.offset + this.limit < this.total) {
      this.offset += this.limit;
      this.load();
    }
  }

  prevPage(): void {
    if (this.offset >= this.limit) {
      this.offset -= this.limit;
      this.load();
    }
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
    if (!confirm(`Delete all rows in the history database (${this.total} shown in this view may be filtered)?`))
      return;
    this.clearing = true;
    this.http
      .delete<{ removed: number }>('/history')
      .pipe(finalize(() => (this.clearing = false)))
      .subscribe({
        next: (r) => {
          this.toast.show(`Cleared ${r.removed} entries.`);
          this.offset = 0;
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

  get pageLabel(): string {
    if (this.total === 0) return '0 of 0';
    return `${this.offset + 1}–${this.offset + this.entries.length} of ${this.total}`;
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
