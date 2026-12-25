import { describe, expect, it } from "vitest";
import type { AccountPlan } from "@/api/plans/types";
import { ranked, whatBreaksIt } from "./ranking";

const plan = (account: string, late: number[], rank: number | null) => ({
  account, late: late.map((amount) => ({ amount })), payments: [{ rank }],
}) as unknown as AccountPlan;

describe("the ranking", () => {
  const plans = [plan("Custody", [5e6, 4e6], 1), plan("Operations", [9e6], null), plan("Quiet", [], null)];
  it("keeps the order of the backend for risk, and leaves out quiet accounts", () => {
    expect(ranked(plans, "risk").map((p) => p.account)).toEqual(["Custody", "Operations"]);
  });
  it("puts the largest single receipt first for amount, also when the totals are equal", () => {
    expect(ranked(plans, "amount").map((p) => p.account)).toEqual(["Operations", "Custody"]);
  });
});

describe("what breaks a payment", () => {
  it("says when receipts must be missing together", () => {
    expect(whatBreaksIt([["A-3", "B-4"]])).toBe("Short if this does not come: A-3 and B-4 together.");
    expect(whatBreaksIt([["A-3"], ["B-4"]])).toBe("Short if this does not come: A-3, or B-4.");
  });
  it("does not blame a receipt when the payment is short in any case", () => {
    expect(whatBreaksIt([[]])).toContain("even if all late money comes");
    expect(whatBreaksIt([])).toBe("");
  });
});
