import type { DataOrigin } from "@/api/position/types";
import { Badge, type Tone } from "./Badge";

const WORDS: Record<DataOrigin, [string, Tone]> = {
  real: ["Your own data", "green"], mixed: ["Your own and made-up data", "blue"], "made-up": ["Made-up data", "amber"],
};

/** Says if figures come from your own files, from the simulated bank, or from both. */
export function OriginBadge({ origin }: { origin: DataOrigin }) {
  const [words, tone] = WORDS[origin];
  return <Badge tone={tone}>{words}</Badge>;
}

/** The same words on every screen that shows a chance or a forecast. */
export function historyWords(source: "real" | "made-up", count: number, unit: "case" | "day" = "case"): string {
  return source === "real" ? `real history, ${count} ${unit}${count === 1 ? "" : "s"}` : "made-up history";
}
