/**
 * File:    src/features/decision/components/card/OptionsTable.tsx
 * Feature: decision
 * Moved:   from src/features/case/card/OptionsTable.tsx. Only the imports changed.
 */
import type { Card } from "@/api/cases/types";
import { Badge } from "@/components/ui/Badge";
import { money } from "@/lib/format";
import { PartList } from "../plan/PartList";

export function OptionsTable({ card, currency }: { card: Card; currency: string }) {
  return (
    <div className="scroll-x">
      <table>
        <thead>
          <tr><th>Choice</th><th className="number">Cost if the {card.kind === "amount" ? "amount is wrong" : "money does not come"}</th>
            <th className="number">Cost if it {card.kind === "amount" ? "is right" : "does"}</th></tr>
        </thead>
        <tbody>
          {card.options.map((o) => (
            <tr key={o.id} className={o.available ? "" : "option-off"}>
              <td>
                <strong>{o.label}</strong> {o.id === card.option && <Badge tone="teal">{card.advice === "wait" ? "Ready if needed" : "Advised"}</Badge>}
                {o.parts && <PartList parts={o.parts} currency={currency} />}
                {o.why_not && <div className="small">Not available. {o.why_not}.</div>}
              </td>
              <td className="number">{money(o.cost_if_needed, currency)}</td>
              <td className="number">{money(o.cost_if_not_needed, currency)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
