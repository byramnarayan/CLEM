/** Shapes that match backend/app/stress. */
import type { Note } from "@/api/core/types";

/** The stress page: its shapes and its requests. They match backend/app/stress. */
export interface Problems { late_receipts: string[]; less_cash: string | number; feeds_down: string[] }

export type StressAnswer = "pays" | "fails" | "cannot_confirm";

export interface TestedPayment {
  id: number; reference: string; party: string; kind: string; amount: number; due_at: string; fixed: boolean;
  account: string; currency: string; answer: StressAnswer; short: number; already: boolean;
}

export interface StressResult { now: string; payments: TestedPayment[]; notes: string[]; headline: string }

export interface Tested { problems: Problems; result: StressResult }

export interface ReceiptName { reference: string; party: string; amount: number }

export interface SmallestProblem {
  id: number; reference: string; party: string; amount: number; due_at: string; account: string; currency: string;
  fixed: boolean; already: boolean; unsure: boolean; short: number; room: number | null; receipts: ReceiptName[];
  pair: { receipts: ReceiptName[]; cash: number | null } | null; realistic: boolean;
}

export interface ScenarioVersion {
  id: number; number: number; version: number; name: string; reason: string; review_on: string; review_due: boolean;
  problems: Problems; saved_by: string; saved_at: string;
  runs: { id: number; run_by: string; run_at: string; headline: string }[];
}

export interface Scenario extends ScenarioVersion { versions: ScenarioVersion[] }

export interface SavedRun {
  id: number; scenario: Omit<ScenarioVersion, "runs">; run_by: string; run_at: string; problems: Problems;
  result: StressResult; same: boolean; picture: object;
}

export interface StressReceipt extends ReceiptName { due_at: string; late: boolean; currency: string }

export interface StressFeed { code: string; name: string; ok: boolean; accounts: string[] }

/** The three figures of an account and its first payment at risk, from the real plan. */
export interface PlanLine {
  account_id: number; account: string; currency: string; headline: string; usable: number; under_review: number; committed: number;
  payment: { reference: string; due_at: string; shortfall: number; decide_by: string | null } | null;
}

export interface StressView {
  plans: PlanLine[];
  now: string; today: StressResult; receipts: StressReceipt[]; feeds: StressFeed[]; smallest: SmallestProblem[];
  realistic_share: number; scenarios: Scenario[]; can_save: boolean; explain: Note[];
}
