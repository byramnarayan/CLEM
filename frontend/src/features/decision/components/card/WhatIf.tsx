/**
 * File:    src/features/decision/components/card/WhatIf.tsx
 * Feature: decision
 * Moved:   from src/features/case/card/WhatIf.tsx. Only the imports changed.
 */
import { useEffect, useState } from "react";
import { useWhatIf } from "@/api/cases/hooks";
import type { Card } from "@/api/cases/types";
import { Notice, Problem } from "@/components/ui/Status";
import { money, percent, smallPercent } from "@/lib/format";

/** Runs the same rules on other numbers. Nothing is saved. */
export function WhatIf({ id, card, currency }: { id: number; card: Card; currency: string }) {
  const [chance, setChance] = useState(Math.round((card.chance ?? 0.5) * 100));
  const [cost, setCost] = useState(Math.round(card.cost_of_failing ?? 25_000));
  const { mutate, data, error } = useWhatIf(id, card.version);
  useEffect(() => {
    const wait = setTimeout(() => mutate({ chance_not_arriving: chance / 100, cost_of_failing: cost }), 250);
    return () => clearTimeout(wait);
  }, [chance, cost, mutate]);
  return (
    <div className="stack">
      <p className="small soft">Nothing here is saved. It shows how the advice would change.</p>
      <label>
        Chance that the money does not come: <strong>{chance}%</strong>
        <input type="range" min={0} max={100} value={chance} onChange={(e) => setChance(Number(e.target.value))} />
      </label>
      <label>
        Cost of missing this payment
        <input type="number" min={0} max={1_000_000_000} value={cost} onChange={(e) => setCost(Math.max(0, Number(e.target.value)))} />
      </label>
      <Problem error={error} />
      {data && (
        <Notice tone="blue">
          <strong>{data.headline}</strong><br />
          {data.break_even !== null && data.chance !== null && (
            <>Acting pays when the chance is above {smallPercent(data.break_even)}. Here it is {percent(data.chance)}, and
              failing costs {money(data.cost_of_failing ?? 0, currency)}.</>
          )}
        </Notice>
      )}
    </div>
  );
}
