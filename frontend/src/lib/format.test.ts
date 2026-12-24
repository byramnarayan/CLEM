import { describe, expect, it } from "vitest";
import { exactMoney, money, smallPercent, time, timeLeft } from "./format";

describe("format", () => {
  it("shows money the way the desk says it", () => {
    expect(money(3_000_000)).toBe("$3M");
    expect(money(7_800_000)).toBe("$7.8M");
    expect(money(441.67)).toBe("$442");
    expect(money(-25_833)).toBe("-$25,833");
    expect(money(-0.2)).toBe("$0");
  });
  it("shows small chances with one digit", () => {
    expect(smallPercent(0.0171)).toBe("1.7%");
    expect(smallPercent(0.7)).toBe("70%");
  });
  it("shows business time and time left", () => {
    expect(time("2026-12-23T08:30:00+00:00")).toBe("14:00");
    expect(timeLeft("2026-12-23T08:00:00Z", "2026-12-23T08:30:00Z")).toBe("in 30 min");
    expect(timeLeft("2026-12-23T08:31:00Z", "2026-12-23T08:30:00Z")).toBe("1 min ago");
    expect(timeLeft("2026-12-23T08:00:00Z", "2026-12-23T09:30:00Z")).toBe("in 1 h 30 min");
  });
});

describe("exactMoney", () => {
  it("keeps the cents, so a sum can be checked by hand", () => {
    expect(exactMoney(25833.33 - 441.67)).toBe("$25,391.66");
    expect(exactMoney(3000000)).toBe("$3,000,000");
  });
});
