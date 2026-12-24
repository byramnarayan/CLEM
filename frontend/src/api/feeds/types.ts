/** Shapes that match backend/app/api/routes/overview.py and uploads.py. */
export interface FeedView {
  id: number; code: string; name: string; state: "healthy" | "silent"; last_signal: string; limit_minutes: number;
  accounts: string[];
}

export interface FeedsView { now: string; feeds: FeedView[] }

export interface BankFileAnswer { entries: number; new: number; already_known: number }

export interface UploadProblem { row: number; column: string; value: string; fix: string }

export interface UploadAnswer {
  rows: number; problem_count: number; problems: UploadProblem[]; new: number; already_known: number; saved: boolean;
}
