/** Shapes that match backend/app/checks. */
export interface CheckAnswer {
  key: string; name: string; why: string; state: "pass" | "fail" | "not_checked"; looked_at: string;
  records: string[]; not_seen: string[]; checked_at: string;
}

export interface ChecksView { now: string | null; checks: CheckAnswer[] }
