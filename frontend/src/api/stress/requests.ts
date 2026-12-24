import { get, post } from "@/api/core/client";
import type { Problems, SavedRun, StressView, Tested } from "./types";

interface NewScenario { name: string; reason: string; review_on: string; problems: Problems }

export const NO_PROBLEMS: Problems = { late_receipts: [], less_cash: "", feeds_down: [] };

/** An empty box means no problem. Anything else goes to the backend, which checks it. */
const toSend = (p: Problems) => ({ ...p, less_cash: p.less_cash === "" ? 0 : Number(p.less_cash) });
const scenario = (s: NewScenario) => ({ ...s, problems: toSend(s.problems) });

export const stressApi = {
  view: () => get<StressView>("/stress"),
  savedRun: (id: number) => get<SavedRun>(`/stress/runs/${id}`),
  /** Nothing is saved. */
  tryProblems: (problems: Problems) => post<Tested>("/stress/try", toSend(problems)),
  save: (s: NewScenario) => post("/stress/scenarios", scenario(s)),
  saveVersion: (number: number, seenVersion: number, s: NewScenario) =>
    post(`/stress/scenarios/${number}/versions`, { ...scenario(s), seen_version: seenVersion }),
  runVersion: (id: number) => post<Tested>(`/stress/versions/${id}/run`),
};
