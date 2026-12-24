/**
 * File:    src/features/proof/services/words.ts
 * Feature: proof
 * Moved:   from src/features/proof/words.ts. Only the imports changed.
 */
import type { AgentCaseResult } from "@/api/proof/types";
import type { Tone } from "@/components/ui/Badge";

const NAMES: Record<string, string> = { "time-of-day average": "Simple forecast", "chronos-3-small": "Chronos 3 Small" };
export const modelName = (name: string) => NAMES[name] ?? name;

/** The range should hold 80% of the real values. Far below is overconfident, far above is too wide to help. */
export function rangeVerdict(share: number): { words: string; tone: Tone } {
  if (share < 0.75) return { words: "Weak: range too narrow", tone: "red" };
  return share > 0.9 ? { words: "Range too wide", tone: "amber" } : { words: "Good", tone: "green" };
}

/** Who gets the credit: the AI, CLEM's own checks, or nobody. */
export function caseVerdict(c: AgentCaseResult): { words: string; tone: Tone } {
  if (c.model_right) return { words: "AI was right", tone: "green" };
  if (c.right) return { words: "CLEM corrected the AI", tone: "amber" };
  return { words: c.used_ai ? "Wrong" : "AI answer not used", tone: "red" };
}
