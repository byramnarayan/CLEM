/**
 * File:    src/features/proof/services/words.test.ts
 * Feature: proof
 * Moved:   from src/features/proof/words.test.ts. Only the imports changed.
 */
import { describe, expect, it, test } from "vitest";
import type { AgentCaseResult } from "@/api/proof/types";
import { caseVerdict, modelName, rangeVerdict, readDays } from "./words";

const result = (part: Partial<AgentCaseResult>) => part as AgentCaseResult;

test("a weak range is called weak", () => {
  expect(rangeVerdict(0.685).words).toContain("Weak");
  expect(rangeVerdict(0.835).tone).toBe("green");
  expect(rangeVerdict(0.97).words).toContain("wide");
});

test("the AI gets no credit for what CLEM corrected", () => {
  expect(caseVerdict(result({ right: true, model_right: true, used_ai: true })).words).toBe("AI was right");
  expect(caseVerdict(result({ right: true, model_right: false, used_ai: true })).words).toContain("CLEM corrected");
  expect(caseVerdict(result({ right: false, model_right: false, used_ai: true })).words).toBe("Wrong");
  expect(caseVerdict(result({ right: false, model_right: false, used_ai: false })).words).toContain("not used");
});

test("an unknown model keeps its own name", () => expect(modelName("new-model")).toBe("new-model"));

describe("the paydays that a senior types", () => {
  it("reads days of the month, and refuses the rest", () => {
    expect(readDays("15, 31")).toEqual([15, 31]);
    expect(readDays(" ")).toEqual([]);
    expect([readDays("32"), readDays("15,"), readDays("first")]).toEqual([null, null, null]);
  });
});
