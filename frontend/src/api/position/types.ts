/** Shapes that match backend/app/api/routes/overview.py. */
export interface Flow {
  id: number; reference: string; party: string; direction: "in" | "out"; kind: string; amount: number;
  settled: number; due_at: string; settled_at: string | null; status: string; hard_deadline: boolean; late: boolean;
  /** Only in a live system: the earlier day on which this was due. */
  carried_from: string | null;
}

export type DataOrigin = "real" | "mixed" | "made-up";

export interface Point { at: string; balance: number }

export interface AccountView {
  id: number; name: string; code: string; bank: string; currency: string; balance: number; feed_ok: boolean;
  figures: { bank_balance: number; usable: number; under_review: number; held_debits: number; committed: number };
  statement: { number: string; state: "proven" | "failed"; reason: string; answered_by: string | null } | null;
  /** Where the money on this account was seen: your own files, the simulated bank, or both. */
  origin: DataOrigin; calendar: string | null; by_file: boolean;
  /** Rows in quarantine. While there are some, the data of this account is not complete. */
  missing_rows: { plan: number; movements: number; total: number };
  /** Only in a live system: where today's opening balance comes from, and if the bank's file came. */
  opening: { day: string; balance: number; state: OpeningState; bank_figure: number | null } | null;
  file: { last: string | null; due_by: string | null; late: boolean; today: boolean } | null;
  /** Years of its calendar without holidays. */
  holidays_missing: number[];
  opening_date: string | null; opening_is_old: boolean;
  held_debits: number; earlier_debits: number; later_debits: number;
  past: Point[]; planned: Point[]; flows: Flow[];
  forecast: { model: string; made_at: string; history: "real" | "made-up"; history_days: number; /** What it knew besides past cash. */ knows: string[]; /** Only money that leaves is planned. */ only_out: boolean; slots: { start: string; low: number; middle: number; high: number }[] } | null;
}

export type OpeningState = "given" | "worked_out" | "confirmed" | "differs" | "corrected" | "kept";

export interface EarlierAccount {
  id: number; name: string; code: string; currency: string; opening: number; closing: number | null; state: OpeningState;
  correction: number; answered_by: string | null; bank_figure: number | null;
  entries: { id: number; reference: string; direction: "in" | "out"; amount: number; status: string; booking_date: string | null; at: string }[];
  flows: { id: number; reference: string; party: string; direction: "in" | "out"; amount: number; due_at: string; status: string; settled_at: string | null }[];
}

export interface EarlierPosition { day: string; accounts: EarlierAccount[] }

export interface PositionView { now: string; accounts: AccountView[] }
