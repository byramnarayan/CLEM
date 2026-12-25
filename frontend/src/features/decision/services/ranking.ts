/**
 * File:    src/features/decision/services/ranking.ts
 * Feature: decision
 * Purpose: The two orders of the ranking. The backend already sorts by risk, so only "by amount" is worked out here.
 */
import type { AccountPlan, PlanPayment } from "@/api/plans/types";

export type Order = "risk" | "amount";

export const lateTotal = (plan: AccountPlan) => plan.late.reduce((sum, r) => sum + r.amount, 0);

/** "Largest first" looks at one receipt at a time, as people do with a list. */
export const largestLate = (plan: AccountPlan) => Math.max(0, ...plan.late.map((r) => r.amount));

/** Accounts where something is late or at risk. */
export function ranked(plans: AccountPlan[], order: Order): AccountPlan[] {
  const shown = plans.filter((p) => p.late.length > 0 || firstRisk(p));
  return order === "risk" ? shown : [...shown].sort((a, b) => largestLate(b) - largestLate(a));
}

export const firstRisk = (plan: AccountPlan): PlanPayment | undefined => plan.payments.find((p) => p.rank === 1);

/** "A-3 and B-4 together", or "A-3, or B-4", or nothing when it is short in any case. */
export function whatBreaksIt(groups: string[][]): string {
  if (groups.length === 0) return "";
  if (groups.some((g) => g.length === 0)) return "It is short even if all late money comes.";
  const names = groups.map((g) => (g.length > 1 ? `${g.join(" and ")} together` : g[0]));
  return `Short if this does not come: ${names.join(", or ")}.`;
}
