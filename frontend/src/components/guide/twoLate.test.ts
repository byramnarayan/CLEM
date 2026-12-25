import { describe, expect, it } from "vitest";
import type { AccountPlan, PlansView } from "@/api/plans/types";
import { creditFile, riskBeforeSize, twoAreLate } from "./twoLate";

const custody = {
  account: "USD Custody", currency: "USD", late: [{ amount: 5e6 }, { amount: 4e6 }],
  payments: [{ reference: "EXT-2001", amount: 14e6, due_at: "2026-01-05T08:30:00Z", shortfall: 2e6, headline: "Wait. Decide by 13:30", rank: 1 }],
} as unknown as AccountPlan;
const operations = { account: "USD Operations", currency: "USD", late: [{ amount: 9e6 }], payments: [] } as unknown as AccountPlan;

describe("the story of two late receipts", () => {
  it("names both receipts, the gap and the advice", () => {
    const sentence = twoAreLate(custody);
    for (const part of ["$5M and $4M", "$14M payment at 14:00", "$2M short", "Decide by 13:30"]) expect(sentence).toContain(part);
  });
  it("says why the largest amount is not first, only when that is true", () => {
    expect(riskBeforeSize({ plans: [custody, operations] } as unknown as PlansView)).toContain("The largest late receipt, $9M, is on USD Operations");
    expect(riskBeforeSize({ plans: [custody] } as unknown as PlansView)).toBe("CLEM puts the payment at risk first.");
  });
  it("writes a bank file with the amount and the reference", () => {
    const file = creditFile("N1", "EXT-1001", "50000000", "2026-01-05T14:05:00+05:30");
    expect(file).toContain('<Amt Ccy="USD">50000000</Amt>');
    expect(file).toContain("<EndToEndId>EXT-1001</EndToEndId>");
  });
});
