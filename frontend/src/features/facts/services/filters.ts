/**
 * File:    src/features/facts/services/filters.ts
 * Feature: facts
 * Purpose: The filters of the entry list, read from the web address. An address that a person changed by hand is safe.
 */
export const STATES = [
  ["all", "All"], ["counted", "Counted"], ["under_review", "Under review"], ["needs_answer", "Needs an answer"], ["held", "Held"],
  ["reversed", "Reversed"], ["copies", "Copies"], ["not_counted", "Not counted"],
] as const;
export const SORTS = [["-time", "Newest first"], ["time", "Oldest first"], ["-amount", "Largest first"], ["amount", "Smallest first"]] as const;

export interface Filters {
  search: string; account: string; state: string; direction: string; min_amount: string; max_amount: string; sort: string; page: string;
}

export const NO_FILTERS: Filters = {
  search: "", account: "", state: "all", direction: "", min_amount: "", max_amount: "", sort: "-time", page: "1",
};

const known = (list: readonly (readonly [string, string])[]) => (text: string) => list.some(([id]) => id === text);
const amount = (text: string) => /^\d{1,15}(\.\d{1,2})?$/.test(text);
const FITS: Record<keyof Filters, (text: string) => boolean> = {
  search: (t) => t.length <= 80, account: (t) => t.length <= 40, state: known(STATES), direction: (t) => t === "in" || t === "out",
  min_amount: amount, max_amount: amount, sort: known(SORTS), page: (t) => /^[1-9]\d{0,4}$/.test(t),
};
const NAMES = Object.keys(NO_FILTERS) as (keyof Filters)[];

export function readFilters(params: { get: (name: string) => string | null }): Filters {
  const found = { ...NO_FILTERS };
  for (const name of NAMES) {
    const text = params.get(name);
    if (text && FITS[name](text)) found[name] = text;
  }
  return found;
}

/** Only what is not the usual value, so the address stays short. */
export function toQuery(filters: Filters): string {
  return new URLSearchParams(NAMES.filter((n) => filters[n] !== NO_FILTERS[n]).map((n) => [n, filters[n]])).toString();
}

export const isFiltered = (f: Filters) => NAMES.some((n) => n !== "page" && n !== "sort" && f[n] !== NO_FILTERS[n]);
