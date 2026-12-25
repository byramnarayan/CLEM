import { get, post } from "@/api/core/client";
import type { Comparison, PlansView, PlanView } from "./types";

export interface Trial { arrives: string[]; missing: string[] }

export const plansApi = {
  list: () => get<PlansView>("/plans"),
  one: (account: number) => get<PlanView>(`/plans/${account}`),
  compare: () => get<Comparison>("/plans/compare"),
  /** Nothing is saved. */
  whatIf: (account: number, trial: Trial) => post<PlanView>(`/plans/${account}/what-if`, trial),
};
