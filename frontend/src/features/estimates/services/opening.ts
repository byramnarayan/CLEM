/**
 * File:    src/features/estimates/services/opening.ts
 * Feature: estimates
 * Purpose: The words for where an opening balance of a live system comes from.
 */
import type { OpeningState } from "@/api/position/types";
import type { Tone } from "@/components/ui/Badge";

export const OPENING: Record<OpeningState, [string, Tone]> = {
  given: ["First balance, given by people", "blue"], worked_out: ["Worked out by CLEM, not confirmed yet", "amber"],
  confirmed: ["Confirmed by the bank", "green"], differs: ["The bank has another balance", "red"],
  corrected: ["Taken from the bank", "green"], kept: ["Kept by the senior", "blue"],
};
