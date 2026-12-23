import { useMutation } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { post } from "@/api/client";
import type { Card } from "@/api/types";
import { Notice, Problem } from "@/components/ui/Status";
import { money, percent, smallPercent } from "@/lib/format";

type Answer = Pick<Card, "headline" | "chance" | "break_even" | "cost_of_failing">;

/** Runs the same rules on other numbers. Nothing is saved. */
export function WhatIf({ id, card, currency }: { id: number; card: Card; currency: string }) {
  const [chance, setChance] = useState(Math.round((card.chance ?? 0.5) * 100));
  const [cost, setCost] = useState(Math.round(card.cost_of_failing ?? 25_000));
  const ask = useMutation({
    mutationFn: () => post<Answer>(`/cases/${id}/what-if?version=${card.version}`, {
      chance_not_arriving: chance / 100, cost_of_failing: cost,
    }),
  });
  const { mutate } = ask;
  useEffect(() => {
    const wait = setTimeout(() => mutate(), 250);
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
      <Problem error={ask.error} />
      {ask.data && (
        <Notice tone="blue">
          <strong>{ask.data.headline}</strong><br />
          {ask.data.break_even !== null && ask.data.chance !== null && (
            <>Acting pays when the chance is above {smallPercent(ask.data.break_even)}. Here it is {percent(ask.data.chance)}, and
              failing costs {money(ask.data.cost_of_failing ?? 0, currency)}.</>
          )}
        </Notice>
      )}
    </div>
  );
}
