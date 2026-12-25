/** Turns numbers and times into the words people see. */
let timezone = "Asia/Kolkata";

export function setTimezone(name: string) {
  timezone = name;
}

export function time(value: string | null | undefined): string {
  if (!value) return "";
  return new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: timezone }).format(
    new Date(value),
  );
}

/** The calendar day of a moment, such as 2026-01-05. */
export function businessDay(value: string): string {
  return new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", day: "2-digit", timeZone: timezone }).format(new Date(value));
}

export function dateTime(value: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: timezone,
  }).format(new Date(value));
}

/** A calendar date without a time, such as a review date or the day of an opening balance. */
export function date(value: string): string {
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(value));
}

const SYMBOLS: Record<string, string> = { USD: "$", INR: "₹" };

/** money(3000000) is "$3M", money(441.67) is "$442". */
export function money(value: number, currency = "USD"): string {
  const symbol = SYMBOLS[currency] ?? `${currency} `;
  const size = Math.abs(value);
  const text = size >= 1_000_000 ? `${Number((size / 1_000_000).toFixed(2))}M` : Math.round(size).toLocaleString("en-US");
  return `${value < 0 && text !== "0" ? "-" : ""}${symbol}${text}`;
}

/** exactMoney(25391.66) is "$25,391.66". Use it where people may check the sum by hand. */
export function exactMoney(value: number, currency = "USD"): string {
  const digits = Number.isInteger(value) ? 0 : 2;
  const text = Math.abs(value).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return `${value < 0 ? "-" : ""}${SYMBOLS[currency] ?? `${currency} `}${text}`;
}

export function percent(share: number, digits = 0): string {
  return `${(share * 100).toFixed(digits)}%`;
}

/** Small chances such as 0.017 need one more digit. */
export function smallPercent(share: number): string {
  return percent(share, share < 0.1 ? 1 : 0);
}

export function minutesBetween(from: string, to: string): number {
  return Math.round((new Date(to).getTime() - new Date(from).getTime()) / 60_000);
}

export function timeLeft(now: string, end: string): string {
  const left = minutesBetween(now, end);
  if (left < 0) return `${span(-left)} ago`;
  return left === 0 ? "now" : `in ${span(left)}`;
}

export function span(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const rest = minutes % 60;
  return `${Math.floor(minutes / 60)} h${rest ? ` ${rest} min` : ""}`;
}
