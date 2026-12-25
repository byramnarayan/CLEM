/**
 * File:    src/features/facts/services/uploads.ts
 * Feature: facts
 * Purpose: The kinds of files that a person can load, and the words for what happened to them.
 */
import type { LoadedFile, WaitingRow } from "@/api/feeds/types";
import type { Tone } from "@/components/ui/Badge";

export const KINDS = {
  expected_flows: "Expected payments and receipts", bank_movements: "Bank movements that happened",
  banks: "Banks", aliases: "Other names of banks", accounts: "Accounts and opening balances",
  holidays: "Holidays of the year (on-call senior only)", payouts: "Payouts that repeat",
  past_delays: "Past receipts of a bank", past_unplanned: "Past unplanned cash of an account",
};
export type Kind = keyof typeof KINDS;

/** All rows load together or not at all, and then a senior must approve them. */
export const needsApproval = (kind: Kind) => ["banks", "aliases", "accounts", "holidays", "payouts"].includes(kind);

export const kindWords = (kind: string) => KINDS[kind as Kind] ?? kind;

/** A file of the loader is saved as "csv expected_flows". A bank file has its own format. */
export const fileWords = (file: Pick<LoadedFile, "format">) =>
  file.format.startsWith("csv ") ? kindWords(file.format.slice(4)) : file.format;

const STATES: Record<WaitingRow["state"], [string, Tone]> = {
  waiting: ["Waiting", "amber"], corrected: ["Corrected", "green"], replaced: ["Replaced", "grey"], dismissed: ["Dismissed", "grey"],
};
export const stateWords = (state: WaitingRow["state"]) => STATES[state];

export const rowCount = (n: number) => `${n} ${n === 1 ? "row" : "rows"}`;
