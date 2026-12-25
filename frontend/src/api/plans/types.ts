/** Shapes that match backend/app/api/v1/decision/services/planner. */
import type { Advice, Option } from "@/api/cases/types";

export interface PlanPayment {
  id: number; reference: string; party: string; amount: number; due_at: string; hard_deadline: boolean;
  advice: Advice; headline: string; option: string | null; shortfall: number; chance: number | null; chance_used: number;
  /** The late receipts that leave this payment short when they are missing together. */
  groups: string[][];
  break_even: number | null; cost_of_failing: number | null; avoidable_loss: number | null; decide_by: string | null;
  options: Option[]; notes: string[]; missing: number | null; at_risk: boolean; due_now: boolean; rank: number | null;
  /** Where the past cases behind the chance come from, for each late bank. */
  history: { party: string; history: "real" | "made-up"; history_cases: number }[];
  forecast_history: { source: "real" | "made-up"; days: number } | null;
}

export interface LateReceipt {
  reference: string; party: string; amount: number; due_at: string;
  /** False when no payment today depends on it. */
  needed: boolean; arrives?: boolean;
}

export interface TimePoint { at: string; label: string; amount: number; without_late: number; with_late: number }

export interface AccountPlan {
  account_id: number; account: string; currency: string; headline: string; version: number | null; usable: number; committed: number;
  payments: PlanPayment[]; late: LateReceipt[]; cases: { id: number; title: string; step: string }[];
  timeline: { points: TimePoint[] };
}

export interface PlansView { now: string; /** False: the plans are only a preview. */ on: boolean; plans: AccountPlan[] }
export interface PlanView extends AccountPlan { now: string; on: boolean; trial?: boolean }

export interface Difference { payment: string; what: string; card: string; plan: string }
export interface Comparison {
  now: string; on: boolean;
  accounts: { account_id: number; account: string; cases: number[]; same: boolean; differences: Difference[] }[];
}
