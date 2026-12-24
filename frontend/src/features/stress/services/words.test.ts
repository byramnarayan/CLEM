/**
 * File:    src/features/stress/services/words.test.ts
 * Feature: stress
 * Moved:   from src/features/stress/words.test.ts. Only the imports changed.
 */
import { describe, expect, it } from "vitest";
import type { SmallestProblem } from "@/api/stress/types";
import { breaks, clear, hasProblem, pairWords, problemWords } from "./words";

const kestrel = { reference: "KST-88210", party: "Kestrel Bank", amount: 6e6 };
const row = {
  id: 1, reference: "CLR-4471", party: "Continental", amount: 8e6, due_at: "2026-01-05T09:00:00Z", account: "Nostro", currency: "USD",
  fixed: true, already: false, unsure: false, short: 0, room: 3e6, receipts: [kestrel], pair: null, realistic: true,
} satisfies SmallestProblem;

describe("the smallest problem in words", () => {
  it("reads like the example in the spec", () => {
    expect(breaks(row)).toBe("The $8M payment at 14:30 fails if Kestrel Bank's $6M is late, or if more than $3M leaves this account unexpectedly.");
  });
  it("names every receipt that is enough", () => {
    expect(breaks({ ...row, receipts: [{ ...kestrel, party: "Aldgate Bank", amount: 4e6 }, kestrel] }))
      .toContain("any one of these is late: Aldgate Bank's $4M, Kestrel Bank's $6M, or if");
  });
  it("says when no single receipt is enough, and when it already fails", () => {
    expect(breaks({ ...row, receipts: [] })).toContain("No single late receipt is enough");
    expect(breaks({ ...row, already: true, short: 3e6 })).toContain("already failing now. It is $3M short");
    expect(breaks({ ...row, already: true, unsure: true, short: 3e6 })).toContain("cannot be confirmed");
  });
  it("never rounds a limit that has cents", () => {
    expect(clear(1_576_651.56, "USD")).toBe("$1,576,651.56");
  });
  it("describes a pair", () => {
    expect(pairWords({ ...row, pair: { receipts: [kestrel], cash: 1e6 } })).toContain("is late and more than $1M leaves the account");
    expect(pairWords({ ...row, pair: { receipts: [kestrel, kestrel], cash: null } })).toContain("are both late");
    expect(pairWords(row)).toBeNull();
  });
});

describe("chosen problems", () => {
  const view = { receipts: [{ ...kestrel, currency: "USD", due_at: "", late: false }], feeds: [{ code: "M", name: "Meridian reports", ok: true, accounts: [] }] };
  it("are named in words, also when a saved receipt is gone", () => {
    expect(problemWords({ late_receipts: ["KST-88210", "OLD-1"], less_cash: "20", feeds_down: ["M"] }, view))
      .toBe("Kestrel Bank's $6M is late, OLD-1 is late, 20% less cash, Meridian reports stops");
  });
  it("are empty at the start", () => {
    expect(hasProblem({ late_receipts: [], less_cash: "", feeds_down: [] })).toBe(false);
    expect(hasProblem({ late_receipts: [], less_cash: "-5", feeds_down: [] })).toBe(true); // the server then says why it is wrong
  });
});
