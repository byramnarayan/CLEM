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

export type ReferenceKind = "accounts" | "banks" | "aliases";

/** One account, bank or alias, with the columns of its file. */
export type ReferenceRecord = Record<string, string | number | null>;

export interface ReferenceRow {
  key: string; source: "yours" | "made-up"; status: "approved" | "not approved" | "change waits"; record: ReferenceRecord;
  /** Only for a bank: its aliases, and its past receipts. */
  aliases?: string[]; history?: "real" | "made-up" | null; cases?: number;
}

export interface ReferenceChange {
  id: number; kind: ReferenceKind; key: string; version: number; old: ReferenceRecord | null; new: ReferenceRecord;
  status: "pending" | "approved" | "rejected"; file: string | null; loaded_by: string; loaded_at: string;
  reason: string | null; answered_by: string | null; answered_at: string | null; may_answer: boolean;
}

export interface CalendarView {
  code: string; name: string; time_zone: string | null; opens: string; closes: string | null; open_days: number[];
}

export interface ReferenceView {
  accounts: ReferenceRow[]; banks: ReferenceRow[]; aliases: ReferenceRow[]; changes: ReferenceChange[];
  calendars: CalendarView[]; may_load: boolean; may_approve: boolean;
}
