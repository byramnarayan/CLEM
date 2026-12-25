/** Shapes that match backend/app/api/routes/overview.py. */
export interface Flow {
  id: number; reference: string; party: string; direction: "in" | "out"; kind: string; amount: number;
  settled: number; due_at: string; settled_at: string | null; status: string; hard_deadline: boolean; late: boolean;
}

export interface Point { at: string; balance: number }

export interface AccountView {
  id: number; name: string; code: string; bank: string; currency: string; balance: number; feed_ok: boolean;
  figures: { bank_balance: number; usable: number; under_review: number; held_debits: number; committed: number };
  statement: { number: string; state: "proven" | "failed"; reason: string; answered_by: string | null } | null;
  held_debits: number; earlier_debits: number; later_debits: number;
  past: Point[]; planned: Point[]; flows: Flow[];
  forecast: { model: string; made_at: string; slots: { start: string; low: number; middle: number; high: number }[] } | null;
}

export interface PositionView { now: string; accounts: AccountView[] }
