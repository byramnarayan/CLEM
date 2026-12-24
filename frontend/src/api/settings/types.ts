/** Shapes that match backend/app/api/routes/settings.py. */
import type { Person } from "@/api/auth/types";

export interface SettingView {
  key: string; label: string; unit: string; help: string; low: number; high: number; value: number | null;
  version: number; set_by: string | null; approved_by: string | null;
}

export interface SettingsView {
  settings: SettingView[];
  changes: {
    id: number; key: string; label: string; old: number | null; new: number; reason: string; status: string;
    asked_by: Person; asked_at: string; answered_by: Person | null;
  }[];
}
