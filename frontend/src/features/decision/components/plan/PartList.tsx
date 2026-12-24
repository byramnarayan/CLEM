/**
 * File:    src/features/decision/components/plan/PartList.tsx
 * Feature: decision
 * Moved:   from src/features/case/plan/PartList.tsx. Only the imports changed.
 */
import type { PlanPart } from "@/api/cases/types";
import { Badge, type Tone } from "@/components/ui/Badge";
import { exactMoney } from "@/lib/format";
import "./plan.css";

const STATES: Record<NonNullable<PlanPart["state"]>, [string, Tone]> = {
  planned: ["Not started", "grey"], waiting: ["On its way", "amber"], done: ["Done", "green"], failed: ["Not confirmed", "red"],
};

/** The steps of a combined plan. Finished steps stay visible, also when another step fails. */
export function PartList({ parts, currency }: { parts: PlanPart[]; currency: string }) {
  return (
    <ol className="plan-parts">
      {parts.map((p) => {
        const state = p.state && STATES[p.state];
        return (
          <li key={p.label}>
            {p.label} <span className="soft">costs {exactMoney(p.cost, currency)}</span> {state && <Badge tone={state[1]}>{state[0]}</Badge>}
          </li>
        );
      })}
    </ol>
  );
}
