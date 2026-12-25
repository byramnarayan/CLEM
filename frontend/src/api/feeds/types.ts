/** Shapes that match backend/app/api/routes/overview.py and uploads.py. */
export interface FeedView {
  id: number; code: string; name: string; state: "healthy" | "silent"; last_signal: string; limit_minutes: number;
  accounts: string[];
}

/** A bank entry that does not count today. */
export interface HeldEntry {
  id: number; account: string; currency: string; reference: string; direction: "in" | "out"; amount: number; reason: string; why: string;
  booking_date: string | null; booked_at: string | null; value_date: string | null; notes: string[]; source: string;
}

export interface FeedsView { now: string; feeds: FeedView[]; held: HeldEntry[] }

/** `held` is only there when something is held. */
export interface BankFileAnswer { entries: number; new: number; already_known: number; held?: HeldEntry[] }

export interface UploadProblem { row: number; column: string; value: string; fix: string }

export interface UploadAnswer {
  rows: number; problem_count: number; problems: UploadProblem[]; new: number; already_known: number; saved: boolean;
}
