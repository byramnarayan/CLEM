/**
 * File:    src/features/facts/services/filters.test.ts
 * Feature: facts
 */
import { describe, expect, it } from "vitest";
import { isFiltered, NO_FILTERS, readFilters, toQuery } from "./filters";
import { change, needsAnswer } from "./words";

describe("filters in the web address", () => {
  it("survives a round trip", () => {
    const filters = { ...NO_FILTERS, search: "INT 22&07", state: "held", min_amount: "1000000", page: "3" };
    expect(readFilters(new URLSearchParams(toQuery(filters)))).toEqual(filters);
    expect(toQuery(NO_FILTERS)).toBe("");
  });
  it("ignores values that make no sense", () => {
    const params = new URLSearchParams("state=wrong&min_amount=-5&max_amount=abc&page=0&sort=x&direction=up&tab=entries");
    expect(readFilters(params)).toEqual(NO_FILTERS);
  });
  it("sorting and paging are not filters", () => {
    expect(isFiltered({ ...NO_FILTERS, sort: "amount", page: "2" })).toBe(false);
    expect(isFiltered({ ...NO_FILTERS, direction: "in" })).toBe(true);
  });
});

describe("words", () => {
  it("shows the effect of an answer first", () => {
    expect(change(12_000_000, 17_000_000, "USD")).toBe("Usable cash changes from $12M to $17M.");
    expect(change(12_000_000, 12_000_000, "USD")).toBe("Usable cash stays $12M.");
    expect(change(12_000_000, null, "USD")).toBe("CLEM checks the entry again. It counts only when it belongs to today.");
  });
  it("counts only the entries that wait for a person", () => {
    const now = "2026-01-05T08:00:00Z";
    const rows = [["HELD_PRIOR_DAY", null], ["HELD_PENDING", null], ["HELD_VALUE_DATE", "2026-01-06"], ["HELD_VALUE_DATE", "2026-01-05"]]
      .map(([reason, value_date]) => ({ reason: reason as string, value_date, direction: "in" as const }));
    expect(needsAnswer(rows, now)).toBe("2");
    expect(needsAnswer([], now)).toBeUndefined();
  });
});
