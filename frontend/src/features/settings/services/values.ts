import { money } from "@/lib/format";

/** A time is saved as hours.minutes: 17.3 is 17:30, and 9.05 is 09:05. */
export function asClock(value: number): string {
  const [hours, minutes] = value.toFixed(2).split(".");
  return `${hours.padStart(2, "0")}:${minutes}`;
}

export function fromClock(time: string): string {
  return time.replace(":", ".");
}

export function show(value: number | null, unit: string): string {
  if (value === null) return "Not set";
  if (unit === "money") return money(value);
  if (unit === "yes or no") return value >= 1 ? "Yes" : "No";
  if (unit === "time") return asClock(value);
  return `${value} ${unit}`.replace(" %", "%");
}
