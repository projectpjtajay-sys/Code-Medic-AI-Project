import { Injectable } from '@angular/core';
import { BehaviorSubject } from 'rxjs';

@Injectable({ providedIn: 'root' })
export class ToastService {
  private readonly message$ = new BehaviorSubject<string | null>(null);
  private timer: ReturnType<typeof setTimeout> | null = null;

  readonly message = this.message$.asObservable();

  show(msg: string, durationMs = 6000): void {
    this.message$.next(msg);
    if (this.timer) clearTimeout(this.timer);
    this.timer = setTimeout(() => {
      this.message$.next(null);
      this.timer = null;
    }, durationMs);
  }

  clear(): void {
    if (this.timer) clearTimeout(this.timer);
    this.message$.next(null);
  }
}
