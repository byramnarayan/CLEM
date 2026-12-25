import { describe, expect, it } from "vitest";
import { asClock, fromClock, show } from "./values";

describe("setting values", () => {
  it("shows a time as a clock and sends it back as it is saved", () => {
    expect(asClock(17.3)).toBe("17:30");
    expect(asClock(9.05)).toBe("09:05");
    expect(asClock(18)).toBe("18:00");
    expect(Number(fromClock("17:30"))).toBe(17.3);
    expect(Number(fromClock("09:05"))).toBe(9.05);
  });
  it("shows the other units in words", () => {
    expect(show(17.3, "time")).toBe("17:30");
    expect(show(1, "yes or no")).toBe("Yes");
    expect(show(7.5, "% a year")).toBe("7.5% a year");
    expect(show(10, "minutes")).toBe("10 minutes");
    expect(show(null, "money")).toBe("Not set");
  });
});
