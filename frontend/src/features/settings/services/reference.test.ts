import { describe, expect, it } from "vitest";
import { calendarWords, differences, recordName } from "./reference";

const account = {
  code: "EUR-STYLE-USD-9", name: "USD Lakeside", bank: "Lakeside Bank", currency: "USD", opening_balance: "1000000.00",
  opening_balance_date: "2026-12-25", minimum_balance: "100000.00", permitted_use: "payments only", calendar: "IN",
};

describe("what a senior agrees to", () => {
  it("shows everything of a new account", () => {
    const shown = differences({ kind: "accounts", old: null, new: account });
    expect(shown).toContain("Opening balance: $1,000,000");
    expect(shown).toHaveLength(9);
  });

  it("shows only what a change changes", () => {
    const next = { ...account, opening_balance: "1300000.50", calendar: "" };
    expect(differences({ kind: "accounts", old: account, new: next })).toEqual([
      "Opening balance: $1,000,000 to $1,300,000.50", "Business day: IN to empty",
    ]);
  });

  it("names an alias with its bank", () => {
    expect(recordName("aliases", { alias: "KESTREL BK", bank: "Kestrel Bank" })).toBe("KESTREL BK means Kestrel Bank");
  });

  it("describes the US business day", () => {
    expect(calendarWords({ code: "US", name: "US dollar payments (Fedwire hours)", time_zone: "America/New_York", opens: "21:00 the evening before", closes: "19:00", open_days: [0, 1, 2, 3, 4] }))
      .toBe("US dollar payments (Fedwire hours): from 21:00 the evening before to 19:00, Monday, Tuesday, Wednesday, Thursday, Friday, America/New_York");
  });
});
