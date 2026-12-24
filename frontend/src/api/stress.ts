/** The stress page: its shapes and its requests. They match backend/app/stress. */
import { useMutation, useQuery } from "@tanstack/react-query";
import { get, post } from "./client";
import type { Note } from "./types";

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
export interface StressView {
  now: string; today: StressResult; receipts: StressReceipt[]; feeds: StressFeed[]; smallest: SmallestProblem[];
  realistic_share: number; scenarios: Scenario[]; can_save: boolean; explain: Note[];
}

export const NO_PROBLEMS: Problems = { late_receipts: [], less_cash: "", feeds_down: [] };

/** An empty box means no problem. Anything else goes to the server, which checks it. */
export const toSend = (p: Problems) => ({ ...p, less_cash: p.less_cash === "" ? 0 : Number(p.less_cash) });

export const useStress = () => useQuery({ queryKey: ["stress"], queryFn: () => get<StressView>("/stress") });
export const useSavedRun = (id: number) =>
  useQuery({ queryKey: ["stress-run", id], queryFn: () => get<SavedRun>(`/stress/runs/${id}`) });
/** Nothing is saved, so the other screens do not refresh. */
export const useTry = () => useMutation({ mutationFn: (p: Problems) => post<Tested>("/stress/try", toSend(p)) });
