import { CommonModule } from '@angular/common';
import { Component, OnDestroy, OnInit } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { Subscription } from 'rxjs';

import { ToastService } from './services/toast.service';

@Component({
  selector: 'app-root',
  imports: [CommonModule, RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css',
})
export class AppComponent implements OnInit, OnDestroy {
  title = 'CodeMedic AI';
  toastMessage: string | null = null;
  private toastSub?: Subscription;

  constructor(private readonly toast: ToastService) {}

  ngOnInit(): void {
    this.toastSub = this.toast.message.subscribe((m) => (this.toastMessage = m));
  }

  ngOnDestroy(): void {
    this.toastSub?.unsubscribe();
  }
}
