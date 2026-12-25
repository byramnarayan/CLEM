import { describe, expect, it } from "vitest";
import { offWords } from "./LiveClock";

describe("the words about a time without CLEM", () => {
  it("names both dates and times", () => {
    expect(offWords({ from: "2027-03-01T04:20:00+00:00", to: "2027-03-08T04:20:00+00:00" }))
      .toContain("CLEM was off from 1 Mar 2027, 09:50, to 8 Mar 2027, 09:50.");
  });
});
