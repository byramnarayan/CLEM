/** Shapes that match backend/app/api/views. */
import type { Person } from "@/api/auth/types";
import type { Note } from "@/api/core/types";
import type { HeldEntry } from "@/api/feeds/types";

export type Advice = "wait" | "act" | "accept_risk" | "hold" | "no_action" | "no_advice" | "check_funding";

/** One step of a combined funding plan. The state is there only after somebody proposed it. */
export interface PlanPart {
  kind: "borrow" | "own_cash" | "delay"; label: string; amount: number; cost: number;
  state?: "planned" | "waiting" | "done" | "failed";
}

export interface CaseRow {
  id: number; type: string; type_name: string; title: string; step: string; critical: boolean;
  critical_by: "rule" | "model" | "person"; priority: number; owner: Person; account: string | null;
  currency: string; clock_ends_at: string | null; clock_label: string | null; escalated: boolean;
  opened_at: string; closed_at: string | null; advice: Advice | null; headline: string | null;
  shortfall: number | null;
}

export interface CasesView { now: string; cases: CaseRow[] }

export interface Option {
  id: string; label: string; cost_if_needed: number; cost_if_not_needed: number; available: boolean;
  why_not: string | null; parts?: PlanPart[]; decide_by?: string;
}

export interface ArrivalFact {
  flow_id: number; party: string; waited: number; left: number; chance: number; low: number; high: number; cases: number;
  arrived: number; based_on: string;
  /** Where these past cases come from. Older cards do not have it. */
  history?: "real" | "made-up"; history_cases?: number;
}

export interface Card {
  version: number; made_at: string; kind: "funding" | "amount"; advice: Advice; headline: string;
  option: string | null; amount: number; shortfall: number; causes: string[]; options: Option[];
  break_even: number | null; cost_of_failing: number | null; decide_by: string | null;
  confidence: "solid" | "close call" | null; chance: number | null; chance_low: number | null;
  chance_high: number | null; notes: string[]; balance: number | null;
  payment: { reference: string; party: string; amount: number; due_at: string; hard_deadline: boolean } | null;
  receipts: { id: number; label: string; amount: number; late: boolean; chance: number }[];
  arrival_facts: ArrivalFact[]; feed_ok: boolean; many_late: boolean; scheduled?: number | null; actual?: number;
  missing?: number; explain: Note[];
  /** Approved funding that is not in the balance yet. Older cards do not have these. */
  committed_funding?: number; not_confirmed?: number;
  /** The careful end of the range. The advice uses it. */
  chance_used?: number;
  /** True when one plan for the whole account gave this advice. */
  joint?: boolean;
  /** Where the past days of the forecast come from. */
  forecast_history?: { source: "real" | "made-up"; days: number } | null;
}

export interface Proposal {
  id: number; card_version: number; option: string; label: string; parts: PlanPart[] | null; amount: number;
  reason: string; status: string;
  proposed_by: Person; proposed_at: string; decided_by: Person | null; decided_at: string | null;
  decision_reason: string | null;
}

/** One payment that was short of cash in this case. */
export interface CasePayment {
  id: number; reference: string; due_at: string | null; amount: number; gap: number; decision: string | null;
  status: string | null; proposed_by: string | null; approved_by: string | null;
  funding: "not_confirmed" | "waiting" | "arrived" | null; result: "waiting" | "settled" | "failed" | "safe";
}

export interface Claim { text: string; records: string[]; problem?: string }

export interface Investigation {
  id: number; made_at: string; mode: "agent" | "template"; model: string | null; cause: string; claims: Claim[];
  rejected_claims: Claim[]; draft: string; seconds: number; note: string; checks: string[];
  tool_calls: { tool: string; records: string[]; chosen_by?: "clem" | "model" }[];
  /** What each record said then. Null for explanations made before CLEM kept this. */
  records: Record<string, Record<string, unknown>> | null;
}

export interface CaseDetail extends CaseRow {
  now: string; account_id: number | null; card: Card | null;
  versions: { version: number; made_at: string; headline: string; advice: Advice; chance: number | null; shortfall: number }[];
  expected: {
    id: number; reference: string; party: string; clearing_agent: string; amount: number; settled: number;
    due_at: string; tolerance: number; status: string;
  } | null;
  past_delays: number[]; past_delays_from: "real" | "made-up" | null; proposals: Proposal[]; payments: CasePayment[];
  funding_to_confirm: { id: number; reference: string; amount: number; due_at: string }[];
  timeline: { id: number; move: string; by: string; at: string; text: string; evidence: string[] }[];
  investigation: Investigation | null; investigating: boolean;
  messages: { id: number; text: string; received_at: string; read_by: string | null; category: string }[];
  suggested_matches: { id: number; rule: string; reason: string; amount: number; reference: string }[];
  outcome: { predicted: number | null; shortfall_happened: boolean | null; actual_cost: number; note: string } | null;
  similar: { case: string; old: string; new: string; reason: string; by: string; at: string } | null;
  why_marked: string;
  /** The plan behind this card, while one plan for each account decides. */
  plan_version: number | null; linked_cases: { id: number; title: string }[];
  /** Only for a checker: the limit is for the whole day. */
  approved_today: { total: number; limit: number } | null;
  /** Why the newest decision can no longer be used. */
  out_of_date: string | null;
  opening_question: { question: string; account: string; opening_balance: number; entry: HeldEntry } | null;
  /** Only in a live system: the bank opens with another balance than CLEM. */
  opening_difference: { day: string; clem: number; bank: number; difference: number } | null;
  can: {
    propose: boolean; answer: number | null; review: boolean; dismiss: boolean; finish: boolean; accept: boolean;
    match: boolean; answer_opening: boolean; confirm_funding: boolean; answer_difference: boolean; answer_twice: boolean;
  };
  reasons: { mark: Record<string, string>; dismiss: Record<string, string> };
}

/** The card, built again from its saved facts. */
export interface CardCheckAnswer { same: boolean; saved: string; rebuilt: string; facts: object }

export type WhatIfAnswer = Pick<Card, "headline" | "chance" | "break_even" | "cost_of_failing">;
