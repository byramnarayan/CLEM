/**
 * File:    src/features/stress/services/words.ts
 * Feature: stress
 * Moved:   from src/features/stress/words.ts. Only the imports changed.
 */
/** Turns stress test answers into sentences. */
import type { Problems, ReceiptName, SmallestProblem, StressAnswer, StressView } from "@/api/stress/types";
import type { Tone } from "@/components/ui/Badge";
import { exactMoney, money, time } from "@/lib/format";

export const ANSWERS: Record<StressAnswer, [string, Tone]> = {
  pays: ["Pays", "green"], fails: ["Fails", "red"], cannot_confirm: ["Cannot confirm", "amber"],
};

/** Short when nothing is lost by it: $3M. Every cent when it matters: $1,576,651.56. */
export function clear(value: number, currency: string): string {
  return value % 10_000 === 0 ? money(value, currency) : exactMoney(value, currency);
}

const receipt = (r: ReceiptName, currency: string) => `${r.party}'s ${clear(r.amount, currency)}`;

export function breaks(row: SmallestProblem): string {
  const name = `The ${clear(row.amount, row.currency)} payment at ${time(row.due_at)}`;
  const show = (v: number) => clear(v, row.currency);
  if (row.unsure) return `${name} cannot be confirmed now, because its bank feed is silent. Without the unseen money it is ${show(row.short)} short.`;
  if (row.already) return `${name} is already failing now. It is ${show(row.short)} short.`;
  const late = row.receipts.map((r) => receipt(r, row.currency));
  const cash = `more than ${show(row.room ?? 0)} leaves this account unexpectedly`;
  if (late.length === 0) return `${name} fails if ${cash}. No single late receipt is enough to break it.`;
  const names = late.length === 1 ? late[0] : `any one of these is late: ${late.join(", ")}`;
  return `${name} fails if ${names}${late.length === 1 ? " is late" : ""}, or if ${cash}.`;
}

export function pairWords(row: SmallestProblem): string | null {
  if (!row.pair) return null;
  const [first, second] = row.pair.receipts;
  if (second) return `Together: it also fails if ${receipt(first, row.currency)} and ${receipt(second, row.currency)} are both late.`;
  const cash = row.pair.cash ?? 0;
  return `Together: it also fails if ${receipt(first, row.currency)} is late and ` +
    (cash > 0 ? `more than ${clear(cash, row.currency)} leaves the account.` : "any cash at all leaves the account.");
}

export function problemWords(problems: Problems, view: Pick<StressView, "receipts" | "feeds">): string {
  const parts = problems.late_receipts.map((name) => {
    const found = view.receipts.find((r) => r.reference === name);
    return found ? `${receipt(found, found.currency)} is late` : `${name} is late`;
  });
  if (Number(problems.less_cash) > 0) parts.push(`${Number(problems.less_cash)}% less cash`);
  for (const code of problems.feeds_down) parts.push(`${view.feeds.find((f) => f.code === code)?.name ?? code} stops`);
  return parts.length ? parts.join(", ") : "No problem";
}

export const hasProblem = (p: Problems) => p.late_receipts.length + p.feeds_down.length > 0 || Number(p.less_cash) !== 0;
