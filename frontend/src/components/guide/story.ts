/** The sentences of the guide. They are built from the case itself, so they are never out of date. */
import type { CaseDetail } from "@/api/cases/types";
import type { AccountView } from "@/api/position/types";
import type { StressResult } from "@/api/stress/types";
import type { ValueCase } from "@/api/value/types";
import { exactMoney, money, time } from "@/lib/format";

export const RECEIPT = "KST-88210";
export const PAYMENT = "CLR-4471";

export function dayStarts(accounts: AccountView[]): string {
  const account = accounts.find((a) => a.flows.some((f) => f.reference === PAYMENT));
  const payment = account?.flows.find((f) => f.reference === PAYMENT);
  const receipt = account?.flows.find((f) => f.reference === RECEIPT);
  if (!account || !payment || !receipt) throw new Error("The demo payments were not found. Please start again.");
  return `Our bank must pay ${money(payment.amount, account.currency)} at ${time(payment.due_at)}. ` +
    `It expects ${money(receipt.amount, account.currency)} from ${receipt.party} first.`;
}

export function ifMoneyIsLate(result: StressResult): string {
  const payment = result.payments.find((p) => p.reference === PAYMENT);
  if (!payment) throw new Error("The demo payment has already left. Please start the guide again.");
  const name = `the ${money(payment.amount, payment.currency)} payment at ${time(payment.due_at)}`;
  return payment.answer === "pays" ? `CLEM tests this before it happens. Without that receipt, ${name} still has enough cash.`
    : `CLEM tests this before it happens. Without that receipt, ${name} is ${money(payment.short, payment.currency)} short.`;
}

export function moneyIsLate(c: CaseDetail): string {
  const missing = c.expected ? c.expected.amount - c.expected.settled : 0;
  const short = c.card?.shortfall ?? 0;
  return `${c.expected?.party ?? "The other bank"} has not sent the ${money(missing, c.currency)}` +
    (short > 0 ? `, so the payment is ${money(short, c.currency)} short.` : ", but the payment still has enough cash.");
}

export function clemAdvises(c: CaseDetail): string {
  return `CLEM shows the likely cause and the proof. Fixed rules, not AI, give the advice: "${c.card?.headline ?? "A person must decide"}".`;
}

export function twoPeopleDecide(c: CaseDetail): string {
  const done = c.proposals.find((p) => p.status === "approved");
  if (!done?.decided_by) throw new Error("The decision was not approved. Please try again.");
  return `${done.proposed_by.name} asked for it, and ${done.decided_by.name} approved it. One person can never do both.`;
}

export function theResult(row: ValueCase | undefined): string {
  if (!row) return "No payment was at risk today, so there is no cost to show.";
  const fix = exactMoney(row.cost_of_fix, row.currency);
  const miss = exactMoney(row.cost_if_missed, row.currency);
  if (row.result === "avoided") return `The payment was made on time. The fix cost ${fix}. Missing the payment would have cost ${miss}.`;
  if (row.result === "not_needed") return `The late money came in time after all. The fix cost ${fix}, and it was not needed.`;
  if (row.result === "missed") return `The payment failed. That cost ${miss}.`;
  if (row.result === "no_cost") return "The late money came in time, so there was no cost.";
  return "The bank has not confirmed the result yet.";
}
