/**
 * File:    src/features/settings/services/reference.ts
 * Feature: settings
 * Purpose: The columns and the words for accounts, banks and aliases. The server checks every value again.
 */
import type { CalendarView, ReferenceChange, ReferenceKind, ReferenceRecord, ReferenceRow } from "@/api/settings/types";
import type { Tone } from "@/components/ui/Badge";
import { exactMoney } from "@/lib/format";

export interface Field { name: string; label: string; help?: string; choices?: string[]; date?: boolean; optional?: boolean }

const GROUPS = ["large banks", "regional banks", "clearing houses", "agents", "own accounts"];

export const FIELDS: Record<ReferenceKind, Field[]> = {
  accounts: [
    { name: "code", label: "Code", help: "It never changes" }, { name: "name", label: "Name" },
    { name: "bank", label: "Bank", help: "A bank that CLEM knows" }, { name: "currency", label: "Currency", help: "USD only" },
    { name: "opening_balance", label: "Opening balance", help: "Written like 1,234.56" },
    { name: "opening_balance_date", label: "Date of the opening balance", date: true },
    { name: "minimum_balance", label: "Minimum balance", help: "Stays when cash moves to another account", optional: true },
    { name: "permitted_use", label: "Permitted use", choices: ["payments only", "any use"] },
    { name: "calendar", label: "Business day", optional: true },
  ],
  banks: [
    { name: "name", label: "Name" }, { name: "group", label: "Group", choices: GROUPS, help: "Banks that behave alike" },
    { name: "bic", label: "BIC", optional: true }, { name: "lei", label: "LEI", optional: true },
    { name: "agent", label: "Clearing bank", optional: true, help: "Empty means the bank itself" },
    { name: "tolerance_minutes", label: "Minutes late before a case", optional: true, help: "Empty means 15" },
  ],
  aliases: [{ name: "alias", label: "Other name" }, { name: "bank", label: "Bank" }],
};

export const ONE: Record<ReferenceKind, string> = { accounts: "account", banks: "bank", aliases: "other name" };

const label = (kind: ReferenceKind, name: string) => FIELDS[kind].find((f) => f.name === name)?.label ?? name;

function value(name: string, found: string | number | null | undefined): string {
  if (found === "" || found === null || found === undefined) return "empty";
  return name.endsWith("balance") ? exactMoney(Number(found)) : String(found);
}

/** What a second person agrees to: everything for a new record, and only the differences for a change. */
export function differences(change: Pick<ReferenceChange, "kind" | "old" | "new">): string[] {
  const { kind, old, new: next } = change;
  return FIELDS[kind].map((f) => f.name)
    .filter((name) => old ? old[name] !== next[name] : next[name] !== "" && next[name] !== null)
    .map((name) => old ? `${label(kind, name)}: ${value(name, old[name])} to ${value(name, next[name])}` : `${label(kind, name)}: ${value(name, next[name])}`);
}

export const STATUS: Record<ReferenceRow["status"], [string, Tone]> = {
  approved: ["Approved", "green"], "not approved": ["Not approved", "amber"], "change waits": ["A change waits", "amber"],
};

export const recordName = (kind: ReferenceKind, record: ReferenceRecord) =>
  kind === "aliases" ? `${record.alias} means ${record.bank}` : String(record.name);

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export function calendarWords(c: CalendarView): string {
  const days = c.open_days.length === 7 ? "every day" : c.open_days.map((d) => DAYS[d]).join(", ");
  return `${c.name}: from ${c.opens} to ${c.closes ?? "midnight"}, ${days}, ${c.time_zone ?? "CLEM's time zone"}`;
}
