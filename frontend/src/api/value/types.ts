/** Shapes that match backend/app/value. */
import type { Note } from "@/api/core/types";
import type { DataOrigin } from "@/api/position/types";

export interface Figure { amount: number; cases: number[] }

export type ValueResult = "avoided" | "not_needed" | "missed" | "no_cost" | "not_known";

export interface ValueCase {
  id: number; title: string; currency: string; result: ValueResult; shortfall: number; cost_if_missed: number;
  cost_of_fix: number; funded: boolean; cost_avoided: number; minutes_to_decide: number | null; counted_with: number | null;
  payment: string; decision: string | null; proposed_by: string | null; approved_by: string | null;
}

export interface ValueTotals {
  currency: string; at_risk_now: Figure; protected: Figure; fix_cost: Figure; cost_avoided: Figure; cost_of_misses: Figure;
  minutes_to_decide: { average: number | null; cases: number[] }; not_known: number[];
}

export interface ValueView {
  now: string; origin: DataOrigin; totals: ValueTotals[]; cases: ValueCase[]; explain: Note[];
  holds: { id: number; title: string; currency: string; actual: number | null; scheduled: number | null; decision: string | null }[];
}
