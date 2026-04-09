import { Routes } from '@angular/router';

import { DashboardComponent } from './dashboard/dashboard.component';
import { HistoryComponent } from './history/history.component';
import { SettingsComponent } from './settings/settings.component';
import { SystemStatusComponent } from './system-status/system-status.component';

export const routes: Routes = [
  { path: '', component: DashboardComponent },
  { path: 'history', component: HistoryComponent },
  { path: 'settings', component: SettingsComponent },
  { path: 'system-status', component: SystemStatusComponent },
  { path: '**', redirectTo: '', pathMatch: 'full' },
];
