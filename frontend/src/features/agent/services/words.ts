/**
 * File:    src/features/agent/services/words.ts
 * Feature: agent
 * Moved:   from src/features/case/agent/proof/words.ts. Only the imports changed.
 */
/** Plain names for the agent's tools and records. */
export const TOOL_NAMES: Record<string, string> = {
  get_decision_card: "The decision card", get_this_cash_flow: "The cash this case is about",
  get_past_delays: "How late this bank was before", get_receipts_today: "All receipts due today",
  get_account_movements: "Cash that moved on this account", get_feed_status: "Whether each bank feed works",
  get_bank_messages: "Messages from this bank",
};

const KINDS: Record<string, string> = {
  FL: "Expected cash", MV: "Cash movement", EV: "Bank message", FD: "Bank feed", PI: "Payment", CARD: "Decision card",
  HIST: "Past receipts",
};

export const recordKind = (id: string) => KINDS[id.split("-")[0]] ?? "Record";

/** "minutes_past_due" becomes "Minutes past due". */
export function fieldName(key: string): string {
  const words = key.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function fieldValue(value: unknown): string {
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return value.map(fieldValue).join(". ");
  if (value !== null && typeof value === "object") {
    return Object.entries(value).map(([key, inner]) => `${fieldName(key)}: ${fieldValue(inner)}`).join(". ");
  }
  return String(value);
}

/** Leaves out the id and empty fields. The agent did not see empty fields either. */
export function shownFields(record: Record<string, unknown>): [string, string][] {
  return Object.entries(record)
    .filter(([key, value]) => key !== "id" && value !== null && value !== "" && !(Array.isArray(value) && value.length === 0))
    .map(([key, value]) => [fieldName(key), fieldValue(value)]);
}
