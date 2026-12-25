/**
 * File:    src/features/facts/services/words.ts
 * Feature: facts
 * Purpose: The words for the states of an entry and of a statement.
 */
import type { EntryRow, HeldEntry, StatementRow } from "@/api/feeds/types";
import type { Tone } from "@/components/ui/Badge";
import { businessDay, money } from "@/lib/format";

const ENTRY: Record<string, [string, Tone]> = {
  new: ["New", "grey"], matched: ["Matched", "green"], accepted: ["Accepted", "green"], unscheduled: ["Unscheduled", "green"],
  suggested: ["Under review", "amber"], duplicate: ["Possible duplicate", "amber"], unexpected: ["Unexpected", "amber"],
  held: ["Held", "amber"], reversal: ["Reversal", "blue"], reversed: ["Reversed", "grey"], replaced: ["Older version", "grey"],
  not_counted: ["Not counted", "grey"],
};
export const entryWords = (e: Pick<EntryRow, "status">): [string, Tone] => ENTRY[e.status] ?? [e.status, "grey"];

const MATCH: Record<string, [string, Tone]> = { confirmed: ["Matched", "green"], suggested: ["Please check", "amber"], rejected: ["Refused", "grey"] };
export const matchWords = (status: string): [string, Tone] => MATCH[status] ?? ["No longer used", "grey"];

export const STATEMENT_WORDS: Record<StatementRow["state"], [string, Tone]> = {
  proven: ["Proven", "green"], failed: ["Does not agree", "red"], not_checked: ["Not checked", "grey"],
};

/** What an answer does to the cash we can use. */
export function change(now: number, after: number | null, currency: string): string {
  if (after === null) return "CLEM checks the entry again. It counts only when it belongs to today.";
  return after === now ? `Usable cash stays ${money(now, currency)}.` : `Usable cash changes from ${money(now, currency)} to ${money(after, currency)}.`;
}

const WAITS_FOR_THE_BANK = ["HELD_PENDING", "HELD_INFO", "HELD_FUTURE"];

/** The number for the tab, or nothing. The same rule as the filter "Needs an answer". */
export function needsAnswer(held: Pick<HeldEntry, "reason" | "value_date" | "direction">[], now: string): string | undefined {
  const waiting = held.filter((e) => !WAITS_FOR_THE_BANK.includes(e.reason)
    && (e.reason !== "HELD_VALUE_DATE" || e.direction === "out" || (e.value_date ?? "") <= businessDay(now)));
  return waiting.length ? String(waiting.length) : undefined;
}
