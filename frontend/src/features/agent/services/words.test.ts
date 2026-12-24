/**
 * File:    src/features/agent/services/words.test.ts
 * Feature: agent
 * Moved:   from src/features/case/agent/proof/words.test.ts. Only the imports changed.
 */
import { describe, expect, it } from "vitest";
import { fieldName, recordKind, shownFields } from "./words";

describe("records in plain words", () => {
  it("names records and fields", () => {
    expect(recordKind("FL-3")).toBe("Expected cash");
    expect(recordKind("XX-1")).toBe("Record");
    expect(fieldName("minutes_past_due")).toBe("Minutes past due");
  });
  it("hides the id and empty fields, and keeps zero and No", () => {
    expect(shownFields({ id: "FL-3", bank: "Kestrel Bank", arrived_at: null, causes: [], late: 0, fixed_deadline: false }))
      .toEqual([["Bank", "Kestrel Bank"], ["Late", "0"], ["Fixed deadline", "No"]]);
  });
  it("opens nested values", () => {
    expect(shownFields({ payment_at_risk: { amount: "$8M", fixed_deadline: true } }))
      .toEqual([["Payment at risk", "Amount: $8M. Fixed deadline: Yes"]]);
  });
});
