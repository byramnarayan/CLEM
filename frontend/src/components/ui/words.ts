import type { Advice } from "@/api/cases/types";
import type { Tone } from "./Badge";

export const ADVICE_TONE: Record<Advice, Tone> = {
  act: "red", wait: "amber", accept_risk: "blue", hold: "red", no_action: "green", no_advice: "grey", check_funding: "red",
};

export const STEP_NAMES: Record<string, string> = {
  detected: "Detected", assigned: "Assigned", investigating: "Investigating", resolving: "Resolving",
  accepting: "Waiting to close", closed: "Closed",
};
export const STEPS = Object.keys(STEP_NAMES);
