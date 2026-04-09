import { CommonModule } from '@angular/common';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit } from '@angular/core';
import { finalize } from 'rxjs/operators';

import type { SystemStatusDto } from '../models/analysis.models';
import { ToastService } from '../services/toast.service';

@Component({
  selector: 'app-system-status',
  imports: [CommonModule],
  templateUrl: './system-status.component.html',
  styleUrl: './system-status.component.css',
})
export class SystemStatusComponent implements OnInit {
  status: SystemStatusDto | null = null;
  loading = false;
  error: string | null = null;

  constructor(
    private readonly http: HttpClient,
    private readonly toast: ToastService
  ) {}

  ngOnInit(): void {
    this.refresh();
  }

  refresh(): void {
    this.loading = true;
    this.error = null;
    this.http
      .get<SystemStatusDto>('/system/status')
      .pipe(finalize(() => (this.loading = false)))
      .subscribe({
        next: (s) => (this.status = s),
        error: (e: HttpErrorResponse) => {
          this.error = e.error?.detail ?? e.message ?? 'Failed to load status';
          this.toast.show(this.error as string);
        },
      });
  }
}
