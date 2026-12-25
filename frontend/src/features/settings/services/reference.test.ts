import { describe, expect, it } from "vitest";
import { calendarWords, changeWord, differences, recordName, repeatWords } from "./reference";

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
    expect(calendarWords({ code: "US", name: "US dollar payments (Fedwire hours)", time_zone: "America/New_York", opens: "21:00 the evening before", closes: "19:00", open_days: [0, 1, 2, 3, 4], years_missing: [], holidays: [] }))
      .toBe("US dollar payments (Fedwire hours): from 21:00 the evening before to 19:00, Monday, Tuesday, Wednesday, Thursday, Friday, America/New_York");
  });

  it("says when a payout is paid", () => {
    const p = { repeats: "weekly", on: "friday", if_closed: "day before", time: "15:00", starts: "2027-01-01", ends: "" };
    expect(repeatWords(p)).toBe("Every friday, or the open day before, at 15:00, from 1 Jan 2027");
    expect(repeatWords({ ...p, repeats: "last business day", on: "", ends: "2027-12-31" })).toBe("Last business day of the month, at 15:00, from 1 Jan 2027 to 31 Dec 2027");
  });

  it("names a holiday, and one that goes away", () => {
    const day = { calendar: "US", date: "2027-07-05", name: "Independence Day", closes_early: "", taken_away: "" };
    expect(recordName("holidays", day)).toBe("US 5 Jul 2027, Independence Day");
    expect([changeWord({ kind: "holidays", old: null, new: day }), changeWord({ kind: "holidays", old: day, new: { ...day, taken_away: "yes" } })]).toEqual(["New", "Taken away"]);
  });
});
