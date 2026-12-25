/** Shapes that match backend/app/api/routes/overview.py and uploads.py. */
export interface FeedView {
  id: number; code: string; name: string; state: "healthy" | "silent"; last_signal: string; limit_minutes: number;
  accounts: string[]; /** People load files for these accounts, so there is no signal to watch. */ by_file: boolean;
}

/** A bank entry that does not count today. */
export interface HeldEntry {
  id: number; account: string; currency: string; reference: string; direction: "in" | "out"; amount: number; reason: string; why: string;
  booking_date: string | null; booked_at: string | null; value_date: string | null; notes: string[]; source: string;
}

export interface FeedsView { now: string; feeds: FeedView[]; held: HeldEntry[] }

/** `held` is only there when something is held. */
export interface BankFileAnswer {
  entries: number; new: number; already_known: number; held?: HeldEntry[]; file_known: boolean; counted: number;
  under_review: number; reversed: number; statements: StatementRow[];
}

/** Which rule linked the entry to an expected payment, and how much of the entry belongs there. */
export interface EntryMatch {
  id: number; expected: string; expected_amount: number; due_at: string; rule: string; rule_code: string; reason: string;
  amount: number; charge: number; status: string; answered_by: string | null; answer_reason: string | null;
}

export interface EntryRow {
  id: number; time: string; account: string; account_code: string; currency: string; bank: string | null;
  direction: "in" | "out"; amount: number; reference: string; servicer_ref: string | null; status: string;
  is_reversal: boolean; reason: string | null; why: string | null; source: string;
  /** More than was planned. It is not usable until a person decides. */
  excess: number; matches: EntryMatch[];
}

export interface EntryPage { now: string; entries: EntryRow[]; total: number; page: number; page_size: number }

export interface EntryChoice { id: "ignore" | "count" | "date" | "not_sure"; label: string; usable_after: number | null }

export interface EntryDetail extends EntryRow {
  booked_at: string | null; booking_date: string | null; value_date: string | null; received_at: string;
  counted_on: string | null; notes: string[]; bank_status: string | null; uetr: string | null;
  end_to_end_id: string | null; message_id: string; versions: EntryRow[]; reverses: EntryRow | null;
  reversed_by: EntryRow[]; copies: { source: string; message_id: string; learned_at: string }[];
  history: { at: string; by: string; from: string; to: string; reason: string }[];
  raw: string; raw_is_cut: boolean; version: number; usable_now: number; answers: EntryChoice[]; may_answer: boolean;
  applied: number; may_match: boolean;
}

export interface EntryAnswer { answer: EntryChoice["id"]; reason: string; version: number; booking_date?: string }

export interface StatementRow {
  id: number; account: string; currency: string; number: string; pages: number; business_date: string;
  state: "proven" | "failed" | "not_checked"; reason: string; opening: number | null; entries_total: number;
  closing: number | null; difference: number | null; answered_by: string | null; answered_at: string | null;
  answer_reason: string | null;
}

export interface StatementsView { now: string; may_answer: boolean; statements: StatementRow[] }

export interface UploadProblem { row: number; column: string; value: string; fix: string }

export interface UploadAnswer {
  rows: number; problem_count: number; problems: UploadProblem[]; new: number; already_known: number; saved: boolean;
  /** Rows with a mistake. They wait, and they are never counted. */
  quarantined: number;
  /** Rows that load, but that a person must look at before they can count. */
  needs_answer: number;
  /** Nothing in the file can load. */
  refused: boolean;
  /** Accounts, banks or aliases that a second person must approve. */
  waits_for_approval: number;
  /** Waiting rows that this file corrected. */
  cleared: number;
}

export interface WaitingRow {
  id: number; file_id: number; file: string; loaded_by: string; kind: string; line: number; accounts: string[];
  number_format: string; state: "waiting" | "corrected" | "replaced" | "dismissed"; made_at: string;
  problems: { column: string; value: string; fix: string }[];
  values: { column: string; help: string; required: boolean; value: string }[];
  answered_by: string | null; answered_at: string | null; reason: string | null;
}

export interface WaitingRows { total: number; rows: WaitingRow[]; may_answer: boolean }

export interface LoadedFile {
  id: number; name: string; format: string; loaded_by: string; loaded_at: string; fingerprint: string;
  rows: number | null; loaded: number | null; quarantined: number | null;
}
