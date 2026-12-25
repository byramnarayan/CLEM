/** Shapes that match backend/app/api/routes/auth.py. */
/** The shapes the server sends. They match backend/app/api/views. */
export interface Person { id: number; name: string; role: string; username: string; role_name?: string }

export interface Me extends Person { role_name: string; may: string[]; timezone: string; /** A real system: no demo controls. */ live: boolean }

export interface PersonRow {
  id: number; name: string; email: string | null; role: string; role_name: string; demo: boolean;
  status: "active" | "invited" | "waiting" | "blocked"; last_sign_in: string | null; /** A link that still works. */ link_open: boolean;
}
export interface PersonChange {
  id: number; user_id: number; name: string; kind: "add" | "role" | "unblock" | "link" | "block";
  old: { role?: string } | null; new: { role?: string; email?: string } | null; reason: string; status: "pending" | "approved" | "rejected" | "done";
  asked_by: string; asked_at: string; answered_by: string | null; answered_at: string | null; answer_reason: string | null; may_answer: boolean;
}
export interface PeopleView { people: PersonRow[]; changes: PersonChange[]; roles: { id: string; name: string }[]; may_manage: boolean; may_approve: boolean }
/** The code is there only when the person must choose a password. */
export interface Approved { code: string | null; sent: boolean | null; name: string }
