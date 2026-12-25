/**
 * File:    src/features/decision/components/planner/LateMoney.tsx
 * Feature: decision
 * Purpose: The late receipts of the account, each with a switch: what if it comes, or never comes?
 */
import type { PlanView } from "@/api/plans/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { money, time } from "@/lib/format";

export type Choice = "now" | "arrives" | "missing";
const CHOICES: [Choice, string][] = [["now", "As it is"], ["arrives", "It arrives"], ["missing", "It does not come"]];

export function LateMoney({ plan, choices, onChoose, onClear }: {
  plan: PlanView; choices: Record<string, Choice>; onChoose: (reference: string, choice: Choice) => void; onClear: () => void;
}) {
  if (plan.late.length === 0) return null;
  return (
    <Panel title="Late money" side={plan.trial && <Button kind="link" onClick={onClear}>Back to the real plan</Button>}>
      <div className="scroll-x">
        <table>
          <thead><tr><th>Receipt</th><th className="number">Amount</th><th>Was due</th><th>Needed today</th><th>What if</th></tr></thead>
          <tbody>
            {plan.late.map((r) => (
              <tr key={r.reference}>
                <td><strong>{r.party}</strong><div className="small soft">{r.reference}</div></td>
                <td className="number">{money(r.amount, plan.currency)}</td>
                <td>{time(r.due_at)}</td>
                <td>{r.needed ? <Badge tone="amber">A payment needs it</Badge> : <Badge tone="grey">Not needed</Badge>}</td>
                <td>
                  <select aria-label={`What if ${r.reference}`} value={choices[r.reference] ?? "now"} onChange={(e) => onChoose(r.reference, e.target.value as Choice)}>
                    {CHOICES.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}
