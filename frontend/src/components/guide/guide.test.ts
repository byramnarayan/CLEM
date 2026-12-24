import { describe, expect, it, vi } from "vitest";
import type { StressResult } from "@/api/stress";
import type { CaseDetail, ValueCase } from "@/api/types";
import { decideWithTwoPeople, moveClockTo, type Tools } from "./actions";
import { STEPS } from "./steps";
import { ifMoneyIsLate, moneyIsLate, theResult } from "./story";

/** A pretend server that keeps the same rules: one person asks, another approves. */
function pretend(start: "none" | "pending" | "approved" = "none", canSwitch = true) {
  let status: string = start;
  let user = "senior";
  const sent: string[] = [];
  const detail = () => ({
    id: 1, expected: { reference: "KST-88210" }, card: { version: 4, option: "borrow", options: [] },
    proposals: status === "none" ? [] : [{ status }], can: { answer: status === "pending" && user === "checker" ? 9 : null },
  });
  const tools: Tools = {
    get: (async (path: string) => (path === "/cases" ? { cases: [{ id: 1, type: "late_receipt" }] } : detail())) as Tools["get"],
    post: async (path) => { sent.push(`${user} ${path}`); status = path.endsWith("propose") ? "pending" : "approved"; },
    switchTo: canSwitch ? async (name) => { user = name; } : null,
    open: vi.fn(),
  };
  return { tools, sent };
}

describe("two people decide", () => {
  it("asks as the treasurer and approves as the checker", async () => {
    const { tools, sent } = pretend();
    await decideWithTwoPeople(tools);
    expect(sent).toEqual(["treasurer /cases/1/propose", "checker /cases/1/proposals/9/answer"]);
  });
  it("can be tried again without asking twice", async () => {
    const waiting = pretend("pending");
    await decideWithTwoPeople(waiting.tools);
    expect(waiting.sent).toEqual(["checker /cases/1/proposals/9/answer"]);
    const finished = pretend("approved");
    await decideWithTwoPeople(finished.tools);
    expect(finished.sent).toEqual([]);
  });
  it("says what to do when it cannot change person", async () => {
    await expect(decideWithTwoPeople(pretend("none", false).tools)).rejects.toThrow("sign in");
  });
});

describe("the clock", () => {
  it("never tries to go back", async () => {
    const post = vi.fn();
    const tools = { get: async () => ({ now: "2026-01-05T09:00:00Z" }), post } as unknown as Tools; // 14:30 in India
    await moveClockTo(tools, "14:00");
    expect(post).not.toHaveBeenCalled();
    await moveClockTo(tools, "14:35");
    expect(post).toHaveBeenCalledWith("/demo/jump", { to: "14:35" });
  });
});

describe("the bad day step", () => {
  it("only runs a test and opens the page with the same problem", async () => {
    const payment = { reference: "CLR-4471", amount: 8e6, due_at: "2026-01-05T09:00:00Z", currency: "USD", answer: "fails", short: 3e6 };
    const post = vi.fn(async () => ({ result: { payments: [payment] } }));
    const open = vi.fn();
    const step = STEPS.find((s) => s.title === "Test a bad day")!;
    const { sentence } = await step.run({ get: vi.fn() as unknown as Tools["get"], post, switchTo: null, open });
    expect(post.mock.calls).toEqual([["/stress/try", { late_receipts: ["KST-88210"] }]]);
    expect(open).toHaveBeenCalledWith("/stress?late=KST-88210");
    expect(sentence).toContain("the $8M payment at 14:30 is $3M short");
  });
  it("stops when the payment has already left", () => {
    expect(() => ifMoneyIsLate({ payments: [] } as unknown as StressResult)).toThrow("start the guide again");
  });
});

describe("the sentences", () => {
  it("use the figures of the case", () => {
    const late = { currency: "USD", expected: { party: "Kestrel Bank", amount: 6e6, settled: 4e6 }, card: { shortfall: 0 } } as CaseDetail;
    expect(moneyIsLate(late)).toBe("Kestrel Bank has not sent the $2M, but the payment still has enough cash.");
  });
  it("never claim a saving that did not happen", () => {
    const row = { currency: "USD", cost_of_fix: 441.67, cost_if_missed: 25833.33 } as ValueCase;
    expect(theResult({ ...row, result: "avoided" })).toContain("would have cost $25,833.33");
    expect(theResult({ ...row, result: "not_needed" })).toContain("was not needed");
    expect(theResult({ ...row, result: "missed" })).toContain("failed");
  });
});
