/**
 * File:    src/features/value/components/ValueFigures.tsx
 * Feature: value
 * Moved:   from src/features/value/ValueFigures.tsx. Only the imports changed.
 */
import type { ValueTotals } from "@/api/value/types";
import { Panel } from "@/components/ui/Panel";
import { exactMoney, span } from "@/lib/format";

interface Props { totals: ValueTotals; chosen: string | null; onChoose: (name: string, cases: number[]) => void }

export function ValueFigures({ totals: t, chosen, onChoose }: Props) {
  const amount = (value: number) => exactMoney(value, t.currency);
  const wait = t.minutes_to_decide;
  const figures: { name: string; value: string; help: string; cases: number[] }[] = [
    { name: "Cash at risk now", value: amount(t.at_risk_now.amount), help: "Missing cash with no approved fix yet", cases: t.at_risk_now.cases },
    { name: "Cost of the fixes", value: amount(t.fix_cost.amount), help: "Price of the funding that people approved", cases: t.fix_cost.cases },
    { name: "Cost avoided", value: amount(t.cost_avoided.amount), help: "Cost of missing, minus the fix. Only after the bank confirms a real shortfall", cases: t.cost_avoided.cases },
    { name: "Cost of missed payments", value: amount(t.cost_of_misses.amount), help: "Payments that failed", cases: t.cost_of_misses.cases },
    { name: "Average time to decide", value: wait.average === null ? "None yet" : span(wait.average), help: "From case opened to approved, on the demo clock", cases: wait.cases },
  ];
  return (
    <Panel title={`Figures in ${t.currency}`}>
      <div className="figures">
        {figures.map((f) => {
          const name = `${f.name} (${t.currency})`;
          return (
            <button key={f.name} type="button" className="figure" aria-pressed={chosen === name} disabled={f.cases.length === 0}
              onClick={() => onChoose(name, f.cases)}>
              <span className="figure-name">{f.name}</span>
              <strong>{f.value}</strong>
              <span className="small soft">{f.help}</span>
            </button>
          );
        })}
      </div>
      {t.not_known.length > 0 && (
        <p className="small soft not-known">{t.not_known.length} {t.not_known.length === 1 ? "case has" : "cases have"} no confirmed result yet, so nothing is counted as avoided for {t.not_known.length === 1 ? "it" : "them"}.</p>
      )}
    </Panel>
  );
}
