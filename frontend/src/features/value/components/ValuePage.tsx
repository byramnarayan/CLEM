/**
 * File:    src/features/value/components/ValuePage.tsx
 * Feature: value
 * Moved:   from src/features/value/ValuePage.tsx. Only the imports changed.
 */
"use client";

import { useState } from "react";
import { useValue } from "@/api/value/hooks";
import { HowCalculated } from "@/components/explain/HowCalculated";
import { DayPicker, useDay } from "@/components/days/DayPicker";
import { OriginBadge } from "@/components/ui/DataOrigin";
import { Panel } from "@/components/ui/Panel";
import { Empty, Loaded } from "@/components/ui/Status";
import { date } from "@/lib/format";
import { HeldPayments } from "./HeldPayments";
import { ValueCases } from "./ValueCases";
import { ValueFigures } from "./ValueFigures";
import "./value.css";

/** What the advice was worth today. Every figure opens the cases behind it. */
export function ValuePage() {
  const day = useDay();
  const query = useValue(day);
  const [chosen, setChosen] = useState<{ name: string; cases: number[] } | null>(null);
  return (
    <Loaded query={query}>
      {(v) => (
        <div className="stack">
          <div>
            <div className="row"><h1>What CLEM's advice was worth {day ? `on ${date(day)}` : "today"}</h1><OriginBadge origin={v.origin} /></div>
            <p className="soft">{v.origin === "real" ? "These figures come from the files that you loaded." : "These are demo figures, not real savings."} Click a figure to see the cases behind it.</p>
            <DayPicker />
          </div>
          {v.totals.length === 0 && <Panel><Empty>No payment has been at risk {day ? "on that day" : "today"}, so there is nothing to add up yet.</Empty></Panel>}
          {v.totals.map((t) => (
            <ValueFigures key={t.currency} totals={t} chosen={chosen?.name ?? null}
              onChoose={(name, cases) => setChosen(chosen?.name === name ? null : { name, cases })} />
          ))}
          {v.explain.length > 0 && <Panel><HowCalculated notes={v.explain} /></Panel>}
          {v.cases.length > 0 && <ValueCases rows={v.cases} only={chosen} onClear={() => setChosen(null)} />}
          {v.holds.length > 0 && <HeldPayments rows={v.holds} />}
        </div>
      )}
    </Loaded>
  );
}
