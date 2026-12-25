/**
 * File:    src/features/settings/services/reference.ts
 * Feature: settings
 * Purpose: The columns and the words for what a second person must approve. The server checks every value again.
 */
import type { CalendarView, ReferenceChange, ReferenceKind, ReferenceRecord, ReferenceRow } from "@/api/settings/types";
import type { Tone } from "@/components/ui/Badge";
import { date, exactMoney } from "@/lib/format";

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
    { name: "file_due_by", label: "Bank file due by", optional: true, help: "Written like 09:00. Empty means no fixed time" },
  ],
  holidays: [
    { name: "calendar", label: "Business day" }, { name: "date", label: "Day", date: true }, { name: "name", label: "Name" },
    { name: "closes_early", label: "Closes early at", optional: true, help: "Written like 13:00. Empty means closed the whole day" },
  ],
  payouts: [
    { name: "name", label: "Name", help: "For example Salaries. It never changes" }, { name: "account", label: "Account" }, { name: "bank", label: "Bank" },
    { name: "direction", label: "Direction", choices: ["out", "in"], help: "out for money we pay" }, { name: "amount", label: "Amount", help: "Written like 1,234.56" },
    { name: "time", label: "Time", help: "Written like 15:00" }, { name: "repeats", label: "Repeats", choices: ["weekly", "monthly", "last business day"] },
    { name: "on", label: "On", optional: true, help: "A weekday such as friday for weekly, or a day from 1 to 31 for monthly" },
    { name: "if_closed", label: "If that day is closed", choices: ["day before", "day after", "skip"] },
    { name: "fixed_deadline", label: "Fixed deadline", choices: ["no", "yes"] }, { name: "late_charge", label: "Late charge", optional: true },
    { name: "starts", label: "First day", date: true }, { name: "ends", label: "Last day", date: true, optional: true },
  ],
  payments: [
    { name: "reference", label: "Payment" }, { name: "action", label: "What", choices: ["change", "cancel"] },
    { name: "amount", label: "Amount", optional: true }, { name: "why", label: "Reason" },
  ],
  banks: [
    { name: "name", label: "Name" }, { name: "group", label: "Group", choices: GROUPS, help: "Banks that behave alike" },
    { name: "bic", label: "BIC", optional: true }, { name: "lei", label: "LEI", optional: true },
    { name: "agent", label: "Clearing bank", optional: true, help: "Empty means the bank itself" },
    { name: "tolerance_minutes", label: "Minutes late before a case", optional: true, help: "Empty means 15" },
  ],
  aliases: [{ name: "alias", label: "Other name" }, { name: "bank", label: "Bank" }],
};

export const ONE: Record<ReferenceKind, string> = { accounts: "account", banks: "bank", aliases: "other name", holidays: "holiday", payouts: "repeating payout", payments: "planned payment" };

const label = (kind: ReferenceKind, name: string) => FIELDS[kind].find((f) => f.name === name)?.label ?? name;

function value(name: string, found: string | number | null | undefined): string {
  if (found === "" || found === null || found === undefined) return "empty";
  return name.endsWith("balance") || name === "amount" || name === "late_charge" ? exactMoney(Number(found)) : String(found);
}

/** What a second person agrees to: everything for a new record, and only the differences for a change. */
export function differences(change: Pick<ReferenceChange, "kind" | "old" | "new">): string[] {
  const { kind, old, new: next } = change;
  return FIELDS[kind].map((f) => f.name)
    .filter((name) => old ? old[name] !== next[name] : (next[name] ?? "") !== "")
    .map((name) => old ? `${label(kind, name)}: ${value(name, old[name])} to ${value(name, next[name])}` : `${label(kind, name)}: ${value(name, next[name])}`);
}

export const STATUS: Record<ReferenceRow["status"], [string, Tone]> = {
  approved: ["Approved", "green"], "not approved": ["Not approved", "amber"], "change waits": ["A change waits", "amber"],
};

export const recordName = (kind: ReferenceKind, record: ReferenceRecord) =>
  kind === "aliases" ? `${record.alias} means ${record.bank}`
    : kind === "holidays" ? `${record.calendar} ${date(String(record.date))}, ${record.name}`
    : kind === "payments" ? `${record.action === "cancel" ? "cancel" : "change"} ${record.reference}` : String(record.name);

/** "Every friday at 15:00, from 1 Jan 2027". */
export function repeatWords(p: ReferenceRecord): string {
  const when = p.repeats === "weekly" ? `Every ${p.on}` : p.repeats === "monthly" ? `Every month on day ${p.on}` : "Last business day of the month";
  const closed = p.repeats === "last business day" ? "" : p.if_closed === "skip" ? ", or not at all when closed" : `, or the open ${p.if_closed}`;
  return `${when}${closed}, at ${p.time}, from ${date(String(p.starts))}${p.ends ? ` to ${date(String(p.ends))}` : ""}`;
}

/** What the change does, in one word for the list. A holiday file can also take days away. */
export function changeWord(c: Pick<ReferenceChange, "kind" | "old" | "new">): string {
  if (c.new.taken_away) return "Taken away";
  return c.old || c.kind === "payments" ? "Change" : "New";
}

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export function calendarWords(c: CalendarView): string {
  const days = c.open_days.length === 7 ? "every day" : c.open_days.map((d) => DAYS[d]).join(", ");
  return `${c.name}: from ${c.opens} to ${c.closes ?? "midnight"}, ${days}, ${c.time_zone ?? "CLEM's time zone"}`;
}
